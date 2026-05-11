#!/usr/bin/env python3
"""CLI client for scope_server WebSocket JSON protocol.

Examples:
  python scope_cli.py ping
  python scope_cli.py info
  python scope_cli.py stream --rate 440 --count 20
  python scope_cli.py send '{"type":"ping"}'
"""

import argparse
import asyncio
import json
from typing import Any

import websockets


def format_json(data: Any) -> str:
    return json.dumps(data, separators=(",", ":"), sort_keys=True)


async def recv_json(ws: websockets.WebSocketClientProtocol, timeout: float = 2.0) -> Any:
    msg = await asyncio.wait_for(ws.recv(), timeout=timeout)
    return json.loads(msg)


async def cmd_ping(url: str) -> int:
    async with websockets.connect(url) as ws:
        hello = await recv_json(ws)
        print(format_json({"event": "hello", "data": hello}))

        await ws.send(json.dumps({"type": "ping"}))
        pong = await recv_json(ws)
        print(format_json({"event": "pong", "data": pong}))
    return 0


async def cmd_info(url: str) -> int:
    async with websockets.connect(url) as ws:
        hello = await recv_json(ws)
        print(format_json(hello))
    return 0


async def cmd_stream(url: str, rate: int, count: int) -> int:
    async with websockets.connect(url) as ws:
        hello = await recv_json(ws)
        print(format_json({"event": "hello", "data": hello}))

        await ws.send(json.dumps({"type": "start_stream", "rate": rate}))
        for _ in range(count):
            msg = await recv_json(ws, timeout=5.0)
            print(format_json(msg))
    return 0


async def cmd_send(url: str, payload: str, count: int) -> int:
    data = json.loads(payload)
    async with websockets.connect(url) as ws:
        hello = await recv_json(ws)
        print(format_json({"event": "hello", "data": hello}))

        await ws.send(json.dumps(data))
        for _ in range(count):
            msg = await recv_json(ws, timeout=5.0)
            print(format_json(msg))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CLI JSON tester for scope_server.py")
    parser.add_argument("--host", default="localhost", help="Scope server host")
    parser.add_argument("--port", type=int, default=8765, help="Scope server port")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("ping", help="Send ping and expect pong")
    sub.add_parser("info", help="Print initial device_info")

    stream = sub.add_parser("stream", help="Start stream and print sample messages")
    stream.add_argument("--rate", type=int, default=440, help="Sampling rate")
    stream.add_argument("--count", type=int, default=10, help="Number of messages to print")

    send = sub.add_parser("send", help="Send raw JSON command and print responses")
    send.add_argument("payload", help="JSON payload, e.g. '{\"type\":\"ping\"}'")
    send.add_argument("--count", type=int, default=1, help="Number of responses to print")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    url = f"ws://{args.host}:{args.port}"

    if args.command == "ping":
        return asyncio.run(cmd_ping(url))
    if args.command == "info":
        return asyncio.run(cmd_info(url))
    if args.command == "stream":
        return asyncio.run(cmd_stream(url, args.rate, args.count))
    return asyncio.run(cmd_send(url, args.payload, args.count))


if __name__ == "__main__":
    raise SystemExit(main())
