#!/usr/bin/env python3
"""
Automated test for scope_server.py

Tests WebSocket connectivity, message format, and data streaming.
Can run without a physical Hantek device (uses mock if device unavailable).
"""

import asyncio
import json
import sys
import logging
from pathlib import Path

# Add repo root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import websockets
except ImportError:
    print("ERROR: websockets not installed. Install with: pip install websockets")
    sys.exit(1)

LOG = logging.getLogger("test_scope")


async def test_websocket_connection():
    """Test basic WebSocket connection."""
    LOG.info("TEST: WebSocket connection...")
    try:
        async with websockets.connect("ws://localhost:8765", ping_interval=None) as ws:
            # Receive device info
            msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
            data = json.loads(msg)
            
            if data.get("type") == "device_info":
                LOG.info(f"  ✓ Received device info: {data['channels']} channels")
                return True
            else:
                LOG.error(f"  ✗ Unexpected message type: {data.get('type')}")
                return False
    except asyncio.TimeoutError:
        LOG.error("  ✗ Timeout waiting for device info")
        return False
    except Exception as e:
        LOG.error(f"  ✗ Connection failed: {e}")
        return False


async def test_ping():
    """Test ping/pong."""
    LOG.info("TEST: Ping/pong...")
    try:
        async with websockets.connect("ws://localhost:8765", ping_interval=None) as ws:
            # Skip device info
            await ws.recv()
            
            # Send ping
            await ws.send(json.dumps({"type": "ping"}))
            
            # Receive pong
            msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
            data = json.loads(msg)
            
            if data.get("type") == "pong":
                LOG.info("  ✓ Ping/pong works")
                return True
            else:
                LOG.error(f"  ✗ Expected pong, got {data.get('type')}")
                return False
    except Exception as e:
        LOG.error(f"  ✗ Ping test failed: {e}")
        return False


async def test_stream():
    """Test data streaming."""
    LOG.info("TEST: Data streaming...")
    try:
        async with websockets.connect("ws://localhost:8765", ping_interval=None) as ws:
            # Skip device info
            await ws.recv()
            
            # Start stream
            await ws.send(json.dumps({"type": "start_stream", "rate": 440}))
            
            # Wait for first sample
            sample_count = 0
            for _ in range(10):
                try:
                    msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    data = json.loads(msg)
                    
                    if data.get("type") == "samples":
                        sample_count += 1
                        channels = data.get("channels", {})
                        
                        if sample_count == 1:
                            LOG.info(f"  ✓ Received first sample with {len(channels)} channels")
                            if len(channels) >= 4:
                                sample_vals = {k: channels[k] for k in list(channels.keys())[:4]}
                                LOG.info(f"    Sample: {sample_vals}")
                        
                        if sample_count >= 5:
                            LOG.info(f"  ✓ Received {sample_count} samples")
                            return True
                
                except asyncio.TimeoutError:
                    LOG.warning(f"  ⚠ Timeout waiting for sample {sample_count + 1}")
            
            if sample_count > 0:
                LOG.info(f"  ⚠ Partial success: got {sample_count} samples (expected 5+)")
                return True
            else:
                LOG.error("  ✗ No samples received")
                return False
    
    except Exception as e:
        LOG.error(f"  ✗ Stream test failed: {e}")
        return False


async def test_trigger_stream():
    """Test burst/trigger command flow using free-run for deterministic capture."""
    LOG.info("TEST: Trigger/burst streaming...")
    try:
        async with websockets.connect("ws://localhost:8765", ping_interval=None) as ws:
            await ws.recv()

            await ws.send(json.dumps({
                "type": "start_stream",
                "mode": "burst",
                "ns_per_div": 500000,
                "vscale": 1.0,
                "trigger_ch": 1,
                "slope": "rising",
                "trigger_level": 2048,
                "free_run": True,
            }))

            saw_capture = False
            sample_count = 0
            for _ in range(12):
                msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                data = json.loads(msg)

                if data.get("type") == "capture_started":
                    saw_capture = True
                    LOG.info(
                        f"  ✓ Burst capture started: {data.get('frame_samples')} samples, trigger CH{data.get('trigger_ch')}"
                    )
                    continue

                if data.get("type") == "samples":
                    sample_count += 1
                    if sample_count >= 3 and saw_capture:
                        LOG.info(f"  ✓ Burst stream produced {sample_count} samples")
                        return True

                if data.get("type") == "error":
                    LOG.error(f"  ✗ Burst stream error: {data.get('msg')}")
                    return False

            LOG.error("  ✗ Burst stream did not produce capture metadata and sample frames")
            return False
    except Exception as e:
        LOG.error(f"  ✗ Trigger stream test failed: {e}")
        return False


async def test_invalid_command():
    """Test error handling for invalid commands."""
    LOG.info("TEST: Invalid command handling...")
    try:
        async with websockets.connect("ws://localhost:8765", ping_interval=None) as ws:
            # Skip device info
            await ws.recv()
            
            # Send invalid command
            await ws.send(json.dumps({"type": "invalid_cmd"}))
            
            # Receive error
            msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
            data = json.loads(msg)
            
            if data.get("type") == "error":
                LOG.info(f"  ✓ Error handling works: {data.get('msg')}")
                return True
            else:
                LOG.error(f"  ✗ Expected error, got {data.get('type')}")
                return False
    except Exception as e:
        LOG.error(f"  ✗ Error test failed: {e}")
        return False


async def main():
    """Run all tests."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s"
    )
    
    LOG.info("Waiting for scope server at ws://localhost:8765...")
    
    # Wait for server to be ready
    for attempt in range(10):
        try:
            async with websockets.connect("ws://localhost:8765", ping_interval=None) as ws:
                await ws.recv()
                LOG.info("✓ Server is ready\n")
                break
        except Exception:
            if attempt < 9:
                await asyncio.sleep(1)
            else:
                LOG.error("✗ Server did not start after 10 attempts")
                return 1
    
    tests = [
        test_websocket_connection,
        test_ping,
        test_stream,
        test_trigger_stream,
        test_invalid_command,
    ]
    
    results = []
    for test_func in tests:
        try:
            result = await test_func()
            results.append(result)
            LOG.info("")
        except Exception as e:
            LOG.error(f"Test crashed: {e}\n")
            results.append(False)
    
    # Summary
    passed = sum(results)
    total = len(results)
    LOG.info(f"SUMMARY: {passed}/{total} tests passed")
    
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
