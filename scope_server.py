#!/usr/bin/env python3
"""
Live oscilloscope WebSocket server.

Streams real-time data from Hantek 1008C device over WebSocket.
Can run standalone or be controlled via CLI commands.

Usage:
  python scope_server.py [--port 8765] [--channels 1 2 3 4]
"""

import asyncio
import json
import logging
import argparse
import sys
from pathlib import Path
from typing import Set

import websockets
from hantek1008 import Hantek1008

LOG = logging.getLogger("scope_server")

# Global device and client tracking
device = None
clients: Set = set()
server_task = None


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


async def handle_client(websocket, path):
    """Handle a new WebSocket client connection."""
    LOG.info(f"Client connected: {websocket.remote_address}")
    clients.add(websocket)
    
    try:
        # Send device info
        if device:
            await websocket.send(json.dumps({
                "type": "device_info",
                "channels": 8,
                "active_channels": list(range(8)),
                "vscales": [device.calibration_data.vscale[i] for i in range(8)],
                "valid_rates": device.valid_roll_mode_sampling_rates(),
                "valid_vscales": device.valid_vscale_factors(),
            }))
        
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
        clients.discard(websocket)


async def handle_command(websocket, cmd: dict):
    """Handle WebSocket commands from client."""
    cmd_type = cmd.get("type")
    
    if cmd_type == "ping":
        await websocket.send(json.dumps({"type": "pong"}))
    
    elif cmd_type == "start_stream":
        rate = cmd.get("rate", 440)
        await stream_data(websocket, rate)
    
    else:
        await websocket.send(json.dumps({"type": "error", "msg": f"Unknown command: {cmd_type}"}))


async def stream_data(websocket, rate: float):
    """Stream live scope data from device to client."""
    if not device:
        await websocket.send(json.dumps({"type": "error", "msg": "Device not connected"}))
        return
    
    try:
        device.set_free_run()
        device.reconfigure(rate=rate, channel_mask=0xFF)
        
        # Stream until client disconnects or error
        sample_num = 0
        for samples in device.request_samples_burst_mode():
            if not websocket.open:
                break
            
            # Convert to V (using calibration)
            channels_v = {}
            for ch in range(8):
                raw = samples.get(ch, 2048)
                volts = (raw - 2048) * device.calibration_data.vscale[ch] / 2048
                channels_v[str(ch)] = round(volts, 4)
            
            await websocket.send(json.dumps({
                "type": "samples",
                "sample_num": sample_num,
                "channels": channels_v,
            }))
            sample_num += 1
    
    except Exception as e:
        LOG.error(f"Stream error: {e}")
        await websocket.send(json.dumps({"type": "error", "msg": str(e)}))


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
