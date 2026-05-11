#!/usr/bin/env python3
"""
Live oscilloscope WebSocket server.

Streams real-time data from Hantek 1008C device over WebSocket.
Can run standalone or be controlled via CLI commands.

Usage:
    python scope_server.py [--port 8765] [--channels 1 2 3 4] [--no-hardware]
"""

import argparse
import asyncio
import json
import logging
import math
import os
import sys
from typing import Any, Set

import websockets
from hantek1008 import Hantek1008

LOG = logging.getLogger("scope_server")
SELF_TEST_DURATION_SEC = 1.0
DEMO_PATTERNS = ("sine", "high-speed")

# Global device and client tracking
device = None
clients: Set = set()
server_task = None
stream_tasks: dict[Any, asyncio.Task] = {}
device_lock = asyncio.Lock()


class _SimulatedScopeDevice:
    hardware_available = False

    def __init__(self, pattern: str = "sine") -> None:
        self._sample_index = 0
        self._burst_index = 0
        self._pattern = pattern if pattern in DEMO_PATTERNS else "sine"

    def close(self) -> None:
        pass

    def get_vscales(self):
        return [1.0] * 8

    @staticmethod
    def channel_count():
        return Hantek1008.channel_count()

    @staticmethod
    def valid_roll_mode_sampling_rates():
        return Hantek1008.valid_roll_mode_sampling_rates()

    @staticmethod
    def valid_burst_mode_ns_per_divs():
        return Hantek1008.valid_burst_mode_ns_per_divs()

    @staticmethod
    def valid_vscale_factors():
        return Hantek1008.valid_vscale_factors()

    @staticmethod
    def demo_patterns():
        return list(DEMO_PATTERNS)

    @property
    def demo_pattern(self) -> str:
        return self._pattern

    def set_demo_pattern(self, pattern: str) -> None:
        if pattern in DEMO_PATTERNS:
            self._pattern = pattern

    def reconfigure(self, **kwargs) -> None:
        self._burst_index = 0

    def _sample_value(self, sample_index: int, channel_index: int, phase_scale: float) -> float:
        phase = sample_index / phase_scale
        channel_phase = channel_index * (math.pi / 4.0)
        if self._pattern == "high-speed":
            return (
                2.5
                + 1.05 * math.sin(phase * 8.0 + channel_phase)
                + 0.30 * math.sin(phase * 24.0 + channel_phase * 2.0)
            )
        return 2.5 + 1.35 * math.sin(phase + channel_phase)

    def set_free_run(self, enabled: bool) -> None:
        pass

    def request_samples_roll_mode_single_row(self, sampling_rate: int = 440):
        del sampling_rate
        while True:
            sample_index = self._sample_index
            self._sample_index += 1
            yield {ch: self._sample_value(sample_index, ch, 8.0) for ch in range(8)}

    def request_samples_burst_mode(self, mode: str = "volt"):
        del mode
        frame_len = 128
        self._burst_index += 1
        return {
            ch: [self._sample_value(self._burst_index * 128 + idx, ch, 8.0) for idx in range(frame_len)]
            for ch in range(8)
        }


def _truthy_env(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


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
                    "hardware_available": getattr(device, "hardware_available", True),
                    "demo_patterns": device.demo_patterns() if hasattr(device, "demo_patterns") else [],
                    "demo_pattern": getattr(device, "demo_pattern", None),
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
    if getattr(device, "hardware_available", True) is False and hasattr(device, "set_demo_pattern"):
        device.set_demo_pattern(str(cmd.get("demo_pattern", getattr(device, "demo_pattern", "sine"))))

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
            sample_num = await stream_roll_data(websocket, rate, sample_num)

        return sample_num

    except asyncio.CancelledError:
        LOG.debug("Stream cancelled for %s", websocket.remote_address)
        raise
    except Exception as e:
        LOG.error(f"Stream error: {e}")
        await websocket.send(json.dumps({"type": "error", "msg": str(e)}))
    finally:
        stream_tasks.pop(websocket, None)


async def stream_roll_data(websocket, rate: float, sample_num: int) -> int:
    """Stream continuous roll-mode samples."""
    self_test_start_time: float | None = None
    self_test_start_sample: int = 0
    self_test_done: bool = False
    self_test_duration = SELF_TEST_DURATION_SEC
    is_simulated = getattr(device, "hardware_available", True) is False
    sample_period = (1.0 / rate) if is_simulated and rate > 0 else 0.0

    async with device_lock:
        row_gen = device.request_samples_roll_mode_single_row(sampling_rate=int(rate))
        for samples in row_gen:
            if getattr(websocket, "closed", False):
                break

            # Server-side self-test: measure achieved rate over first 5 seconds
            if not self_test_done:
                now = asyncio.get_event_loop().time()
                if self_test_start_time is None:
                    self_test_start_time = now
                    self_test_start_sample = sample_num
                elif now - self_test_start_time >= self_test_duration:
                    elapsed = now - self_test_start_time
                    achieved = (sample_num - self_test_start_sample) / elapsed
                    deviation_pct = (achieved - rate) / rate * 100 if rate > 0 else 0.0
                    await websocket.send(json.dumps({
                        "type": "self_test_result",
                        "mode": "roll",
                        "expected_rate": rate,
                        "achieved_rate": round(achieved, 1),
                        "duration_sec": round(elapsed, 2),
                        "deviation_pct": round(deviation_pct, 1),
                        "pass": abs(deviation_pct) <= 10,
                    }))
                    self_test_done = True

            channels_v = {str(ch): round(float(samples.get(ch, 0.0)), 4) for ch in range(8)}
            await websocket.send(json.dumps({
                "type": "samples",
                "sample_num": sample_num,
                "channels": channels_v,
                "mode": "roll",
            }))
            sample_num += 1
            await asyncio.sleep(sample_period if is_simulated else 0)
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
    max_captures_raw = cmd.get("max_captures")
    max_captures = int(max_captures_raw) if max_captures_raw is not None else None
    captures_sent = 0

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



        while not getattr(websocket, "closed", False):
            frame = device.request_samples_burst_mode(mode="volt")
            if not frame:
                continue

            captures_sent += 1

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

            if max_captures is not None and captures_sent >= max_captures:
                break

    return sample_num


async def main_server(port: int, channels: list, no_hardware: bool = False):
    """Start the WebSocket server."""
    global device

    device = None
    if no_hardware:
        LOG.warning("No-hardware mode enabled; USB device connection disabled")
        device = _SimulatedScopeDevice()
    else:
        try:
            device = Hantek1008()
            device.connect()
            device.init()
            LOG.info(f"Device connected: 8 channels, valid rates: {device.valid_roll_mode_sampling_rates()}")
        except Exception as e:
            LOG.error(f"Failed to connect device: {e}")
            sys.exit(1)

    # Start WebSocket server
    async with websockets.serve(handle_client, "localhost", port):
        LOG.info(f"Scope server listening on ws://localhost:{port}")
        try:
            await asyncio.Future()  # run forever
        except KeyboardInterrupt:
            LOG.info("Shutting down...")
            if device is not None:
                device.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Live oscilloscope WebSocket server")
    parser.add_argument("--port", type=int, default=8765, help="WebSocket port")
    parser.add_argument("--channels", type=int, nargs="+", default=[1,2,3,4], help="Channels to stream")
    parser.add_argument("-v", "--verbose", action="store_true", help="Debug logging")
    parser.add_argument("--no-hardware", action="store_true", help="Disable USB device access (tests/dev)")
    
    args = parser.parse_args()
    
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s"
    )

    env_no_hw = _truthy_env(os.getenv("HANTEK_NO_HW", "0"))
    no_hardware = args.no_hardware or env_no_hw
    if env_no_hw and not args.no_hardware:
        LOG.info("No-hardware mode enabled via HANTEK_NO_HW environment variable")

    asyncio.run(main_server(args.port, args.channels, no_hardware=no_hardware))
