#!/usr/bin/env python3
"""
Live oscilloscope WebSocket server.

Streams real-time data from Hantek 1008C device over WebSocket.
Can run standalone or be controlled via CLI commands.

Usage:
  python scope_server.py [--port 8766] [--channels 1 2 3 4]
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from typing import Any, Optional, Set

import websockets
from hantek1008 import Hantek1008

LOG = logging.getLogger("scope_server")

# Global device and client tracking
device = None
clients: Set = set()
server_task = None
stream_tasks: dict[Any, asyncio.Task] = {}
device_lock = asyncio.Lock()

# Test constant
SELF_TEST_DURATION_SEC = 1.0


class _SimulatedScopeDevice:
    """Simulated device for testing without hardware."""

    def __init__(self, pattern: str = "sine") -> None:
        self.pattern = pattern
        self.hardware_available = False

    @staticmethod
    def demo_patterns():
        return ["sine", "high-speed"]

    def get_vscales(self):
        return [1.0] * 8

    @staticmethod
    def channel_count():
        return 8

    @staticmethod
    def valid_roll_mode_sampling_rates():
        return [440, 220]

    @staticmethod
    def valid_burst_mode_ns_per_divs():
        return [100_000, 200_000, 500_000, 1_000_000]

    @staticmethod
    def valid_vscale_factors():
        return [0.02, 0.125, 1.0]

    def reconfigure(self, **kwargs):
        pass

    def set_free_run(self, val):
        pass

    def request_samples_roll_mode_single_row(self, sampling_rate=440, mode="volt"):
        """Generate simulated samples with pattern-dependent waveforms."""
        import math
        sample_count = 0
        while True:
            row = {}
            for ch in range(8):
                if self.pattern == "high-speed":
                    # Triangle wave for high-speed pattern
                    t = (sample_count + ch) * 0.01
                    val = 0.5 * (2.0 * (t - math.floor(t + 0.5)))
                else:
                    # Sine wave for default pattern
                    t = (sample_count + ch) * 0.1
                    val = 0.5 * math.sin(2 * math.pi * t)
                row[ch] = val
            sample_count += 1
            yield row

    def request_samples_burst_mode(self, mode="volt"):
        # 4 samples per channel — small frame to keep tests fast
        return {i: [0.0, 0.1 * (i + 1), -0.1 * (i + 1), 0.0] for i in range(8)}

    def close(self):
        pass


class SoftwareTrigger:
    """Edge-trigger detector for roll-mode software triggering.

    Watches a single channel for rising or falling threshold crossings.
    Emits at most one trigger per holdoff window to prevent re-triggering
    on the same edge.
    """

    def __init__(self, channel: int, slope: str, level_v: float, holdoff: int = 20, hysteresis: float = 0.0) -> None:
        self.channel = channel      # 0-indexed
        self.slope = slope          # "rising" | "falling"
        self.level_v = level_v
        self.holdoff = holdoff      # minimum samples between triggers
        self.hysteresis = hysteresis  # voltage band; widens threshold to suppress noise
        self._prev: Optional[float] = None
        self._holdoff_count: int = 0

    def reset(self) -> None:
        self._prev = None
        self._holdoff_count = 0

    def update(self, channels_v: dict) -> bool:
        """Feed one sample row. Returns True if trigger fires this sample."""
        curr = float(channels_v.get(str(self.channel), 0.0))
        prev = self._prev
        self._prev = curr

        if self._holdoff_count > 0:
            self._holdoff_count -= 1
            return False

        if prev is None:
            return False

        h = self.hysteresis / 2
        if self.slope == "rising" and prev < self.level_v - h <= curr:
            self._holdoff_count = self.holdoff
            return True
        if self.slope == "falling" and prev > self.level_v + h >= curr:
            self._holdoff_count = self.holdoff
            return True
        return False


async def broadcast(message: dict):
    """Send message to all connected WebSocket clients."""
    if not clients:
        return
    msg_str = json.dumps(message)
    disconnected = set()
    for ws in clients:
        try:
            await ws.send(msg_str)
        except Exception as e:
            LOG.debug(f"Client send failed: {e}")
            disconnected.add(ws)
    
    # Clean up dead connections
    for ws in disconnected:
        clients.discard(ws)


async def handle_client(websocket, path=None):
    """Handle a new WebSocket client connection."""
    LOG.info(f"Client connected: {websocket.remote_address}")
    clients.add(websocket)
    
    try:
        # Send device info
        if device:
            try:
                await websocket.send(json.dumps({
                    "type": "device_info",
                    "channels": 8,
                    "active_channels": list(range(8)),
                    "vscales": device.get_vscales(),
                    "valid_rates": device.valid_roll_mode_sampling_rates(),
                    "valid_ns_per_divs": device.valid_burst_mode_ns_per_divs(),
                    "valid_vscales": device.valid_vscale_factors(),
                }))
            except Exception as e:
                LOG.error(f"Failed to send device info: {e}")
                await websocket.send(json.dumps({"type": "error", "msg": str(e)}))
        
        # Keep connection alive
        async for msg in websocket:
            try:
                cmd = json.loads(msg)
                await handle_command(websocket, cmd)
            except json.JSONDecodeError:
                await websocket.send(json.dumps({"type": "error", "msg": "Invalid JSON"}))
    except websockets.exceptions.ConnectionClosed:
        LOG.info(f"Client disconnected: {websocket.remote_address}")
    finally:
        await stop_stream(websocket)
        clients.discard(websocket)


async def handle_command(websocket, cmd: dict):
    """Handle WebSocket commands from client."""
    cmd_type = cmd.get("type")
    
    if cmd_type == "ping":
        await websocket.send(json.dumps({"type": "pong"}))
    
    elif cmd_type == "start_stream":
        await start_stream(websocket, cmd)

    elif cmd_type == "stop_stream":
        await stop_stream(websocket)
        await websocket.send(json.dumps({"type": "stopped"}))
    
    else:
        await websocket.send(json.dumps({"type": "error", "msg": f"Unknown command: {cmd_type}"}))


async def stop_stream(websocket) -> None:
    """Cancel any active stream task for this client."""
    task = stream_tasks.pop(websocket, None)
    if task is None:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


async def stop_other_streams(current_websocket) -> None:
    """Preempt all other active streams because the USB device is exclusive."""
    for websocket in list(stream_tasks.keys()):
        if websocket == current_websocket:
            continue
        await stop_stream(websocket)
        try:
            await websocket.send(json.dumps({
                "type": "stopped",
                "reason": "preempted_by_new_stream",
            }))
        except Exception:
            pass


async def start_stream(websocket, cmd: dict) -> None:
    """Start or restart a background stream task for this client."""
    await stop_other_streams(websocket)
    await stop_stream(websocket)
    task = asyncio.create_task(stream_data(websocket, cmd))
    stream_tasks[websocket] = task


async def stream_data(websocket, cmd: dict):
    """Stream live scope data from device to client."""
    if not device:
        await websocket.send(json.dumps({"type": "error", "msg": "Device not connected"}))
        return

    rate = float(cmd.get("rate", 440))
    mode = cmd.get("mode", "roll")

    try:
        sample_num = 0
        await websocket.send(json.dumps({
            "type": "stream_started",
            "mode": mode,
            "rate": rate,
        }))

        if mode == "burst":
            sample_num = await stream_burst_data(websocket, cmd, sample_num)
        else:
            sample_num = await stream_roll_data(websocket, rate, sample_num, cmd)

        return sample_num

    except asyncio.CancelledError:
        LOG.debug("Stream cancelled for %s", websocket.remote_address)
        raise
    except Exception as e:
        LOG.error(f"Stream error: {e}")
        await websocket.send(json.dumps({"type": "error", "msg": str(e)}))
    finally:
        stream_tasks.pop(websocket, None)


async def stream_roll_data(websocket, rate: float, sample_num: int, cmd: Optional[dict] = None) -> int:
    """Stream continuous roll-mode samples with optional software trigger detection."""
    cmd = cmd or {}
    free_run = bool(cmd.get("free_run", True))
    trig_ch = int(cmd.get("trigger_ch", 1)) - 1
    slope = cmd.get("slope", "rising")
    trig_level_adc = int(cmd.get("trigger_level", 2048))
    trig_level_v = (trig_level_adc / 4095.0) * 5.0 - 2.5
    holdoff = int(cmd.get("holdoff", 20))
    hysteresis = float(cmd.get("hysteresis", 0.0))

    sw_trig: Optional[SoftwareTrigger] = (
        None if free_run
        else SoftwareTrigger(channel=trig_ch, slope=slope, level_v=trig_level_v, holdoff=holdoff, hysteresis=hysteresis)
    )

    self_test_sent = False
    self_test_start = time.time()

    async with device_lock:
        try:
            row_gen = device.request_samples_roll_mode_single_row(sampling_rate=int(rate), mode="volt")
        except TypeError:
            # Keep compatibility with test doubles that only accept sampling_rate.
            row_gen = device.request_samples_roll_mode_single_row(sampling_rate=int(rate))
        for samples in row_gen:
            if getattr(websocket, "closed", False):
                break

            channels_v = {str(ch): round(float(samples.get(ch, 0.0)), 4) for ch in range(8)}

            if sw_trig is not None and sw_trig.update(channels_v):
                await websocket.send(json.dumps({
                    "type": "trigger_event",
                    "source": "software",
                    "trigger_ch": trig_ch + 1,
                    "slope": slope,
                    "trigger_level": trig_level_adc,
                    "trigger_level_v": round(trig_level_v, 3),
                    "sample_num": sample_num,
                    "mode": "roll",
                }))

            await websocket.send(json.dumps({
                "type": "samples",
                "sample_num": sample_num,
                "channels": channels_v,
                "mode": "roll",
            }))
            sample_num += 1

            if not self_test_sent:
                elapsed = time.time() - self_test_start
                if elapsed >= SELF_TEST_DURATION_SEC:
                    expected = rate * SELF_TEST_DURATION_SEC
                    status = "pass" if sample_num >= expected * 0.8 else "warn"
                    await websocket.send(json.dumps({
                        "type": "self_test_result",
                        "status": status,
                        "samples_collected": sample_num,
                        "expected": int(expected),
                    }))
                    self_test_sent = True

            await asyncio.sleep(0)
    return sample_num


async def stream_burst_data(websocket, cmd: dict, sample_num: int) -> int:
    """Stream repeated burst captures, flattened into the existing sample message format."""
    active_channels = sorted({int(ch) - 1 for ch in cmd.get("channels", list(range(1, 9)))})
    if not active_channels:
        active_channels = list(range(8))

    vscale = float(cmd.get("vscale", 1.0))
    vscales = [vscale] * device.channel_count()
    ns_per_div = int(cmd.get("ns_per_div", 500_000))
    trigger_channel = int(cmd.get("trigger_ch", 1)) - 1
    trigger_slope = cmd.get("slope", "rising")
    trigger_level = int(cmd.get("trigger_level", 2048))
    pre_samples = int(cmd.get("pre_samples", 2016))
    free_run = bool(cmd.get("free_run", False))
    max_captures = int(cmd.get("max_captures", 0))

    async with device_lock:
        device.reconfigure(
            active_channels=active_channels,
            vscales=vscales,
            ns_per_div=ns_per_div,
            trigger_channel=trigger_channel,
            trigger_slope=trigger_slope,
            trigger_level=trigger_level,
            pre_samples=pre_samples,
        )
        device.set_free_run(free_run)

        captures_done = 0
        while not getattr(websocket, "closed", False):
            if max_captures > 0 and captures_done >= max_captures:
                break

            frame = device.request_samples_burst_mode(mode="volt")
            if not frame:
                continue

            frame_len = len(next(iter(frame.values())))
            await websocket.send(json.dumps({
                "type": "capture_started",
                "mode": "burst",
                "frame_samples": frame_len,
                "ns_per_div": ns_per_div,
                "trigger_ch": trigger_channel + 1,
                "slope": trigger_slope,
                "trigger_level": trigger_level,
                "free_run": free_run,
            }))
            # Unified trigger event — same shape as software trigger so GUI handles both identically
            if not free_run:
                trig_level_v = round((trigger_level / 4095.0) * 5.0 - 2.5, 3)
                await websocket.send(json.dumps({
                    "type": "trigger_event",
                    "source": "hardware",
                    "trigger_ch": trigger_channel + 1,
                    "slope": trigger_slope,
                    "trigger_level": trigger_level,
                    "trigger_level_v": trig_level_v,
                    "sample_num": sample_num,
                    "mode": "burst",
                }))

            for idx in range(frame_len):
                if getattr(websocket, "closed", False):
                    break
                channels_v = {}
                for ch in range(8):
                    values = frame.get(ch)
                    channels_v[str(ch)] = round(float(values[idx]), 4) if values and idx < len(values) else 0.0

                await websocket.send(json.dumps({
                    "type": "samples",
                    "sample_num": sample_num,
                    "channels": channels_v,
                    "mode": "burst",
                    "capture_index": idx,
                    "capture_size": frame_len,
                }))
                sample_num += 1
                await asyncio.sleep(0)

            captures_done += 1

    return sample_num


async def main_server(port: int, channels: list, no_hardware: bool = False):
    """Start the WebSocket server."""
    global device

    if no_hardware:
        device = _SimulatedScopeDevice()
        LOG.info("No-hardware mode: simulated device active")
    else:
        try:
            device = Hantek1008()
            device.connect()
            device.init()
            LOG.info(f"Device connected: 8 channels, valid rates: {device.valid_roll_mode_sampling_rates()}")
        except Exception as e:
            LOG.error(f"Failed to connect device: {e}")
            sys.exit(1)

    async with websockets.serve(handle_client, "localhost", port):
        LOG.info(f"Scope server listening on ws://localhost:{port}")
        try:
            await asyncio.Future()  # run forever
        except KeyboardInterrupt:
            LOG.info("Shutting down...")
            device.close()


def print_info():
    """Print device capabilities and exit (--info mode)."""
    try:
        d = Hantek1008()
        d.connect()
        d.init()
        print("Hantek 1008C")
        print(f"  Channels  {d.channel_count()}")
        print(f"  Rates     {', '.join(str(r) for r in sorted(d.valid_roll_mode_sampling_rates(), reverse=True))} Sa/s")
        print(f"  Burst     {min(d.valid_burst_mode_ns_per_divs())} .. {max(d.valid_burst_mode_ns_per_divs())} ns/div")
        print(f"  V-scales  {', '.join(str(v) for v in d.valid_vscale_factors())} V/div")
        d.close()
    except Exception as e:
        print(f"Device unavailable: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Live oscilloscope WebSocket server")
    parser.add_argument("--port", type=int, default=8766, help="WebSocket port")
    parser.add_argument("--channels", type=int, nargs="+", default=[1,2,3,4], help="Channels to stream")
    parser.add_argument("-v", "--verbose", action="store_true", help="Debug logging")
    parser.add_argument("--no-hardware", action="store_true",
                        help="Simulated device — no USB required (also: HANTEK_NO_HW=1)")
    parser.add_argument("--info", action="store_true", help="Print device capabilities and exit")

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s"
    )

    if args.info:
        print_info()
        sys.exit(0)

    no_hardware = args.no_hardware or bool(os.environ.get("HANTEK_NO_HW"))
    asyncio.run(main_server(args.port, args.channels, no_hardware=no_hardware))
