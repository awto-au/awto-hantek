#!/usr/bin/env python3
"""
Live oscilloscope WebSocket server.

Streams real-time data from Hantek 1008C device over WebSocket.
Can run standalone or be controlled via CLI commands.

Usage:
  python scope_server.py [--port 8765] [--channels 1 2 3 4]
"""

import argparse
import asyncio
import json
import logging
import sys
from typing import Any, Set

import websockets
from hantek1008 import Hantek1008

LOG = logging.getLogger("scope_server")

# Global device and client tracking
device = None
clients: Set = set()
server_task = None
stream_tasks: dict[Any, asyncio.Task] = {}
device_lock = asyncio.Lock()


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
    async with device_lock:
        row_gen = device.request_samples_roll_mode_single_row(sampling_rate=int(rate), mode="volt")
        for samples in row_gen:
            if getattr(websocket, "closed", False):
                break
            channels_v = {str(ch): round(float(samples.get(ch, 0.0)), 4) for ch in range(8)}
            await websocket.send(json.dumps({
                "type": "samples",
                "sample_num": sample_num,
                "channels": channels_v,
                "mode": "roll",
            }))
            sample_num += 1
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


async def main_server(port: int, channels: list):
    """Start the WebSocket server."""
    global device
    
    # Connect device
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
            device.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Live oscilloscope WebSocket server")
    parser.add_argument("--port", type=int, default=8765, help="WebSocket port")
    parser.add_argument("--channels", type=int, nargs="+", default=[1,2,3,4], help="Channels to stream")
    parser.add_argument("-v", "--verbose", action="store_true", help="Debug logging")
    
    args = parser.parse_args()
    
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s"
    )
    
    asyncio.run(main_server(args.port, args.channels))
