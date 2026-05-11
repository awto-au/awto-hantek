import asyncio
import json
import unittest

import scope_server


class _FakeWebSocket:
    def __init__(self) -> None:
        self.closed = False
        self.sent = []

    async def send(self, payload: str) -> None:
        self.sent.append(json.loads(payload))


class _FakeDevice:
    def get_vscales(self):
        return [1.0] * 8

    @staticmethod
    def valid_roll_mode_sampling_rates():
        return [440, 220]

    @staticmethod
    def valid_vscale_factors():
        return [0.02, 0.125, 1.0]

    def request_samples_roll_mode_single_row(self, sampling_rate=440, mode="volt"):
        rows = [
            {i: 0.0 for i in range(8)},
            {i: 0.01 * (i + 1) for i in range(8)},
            {i: -0.02 * (i + 1) for i in range(8)},
        ]
        for row in rows:
            yield row


class TestScopeServerFast(unittest.TestCase):
    def test_handle_command_ping(self) -> None:
        ws = _FakeWebSocket()
        asyncio.run(scope_server.handle_command(ws, {"type": "ping"}))
        self.assertEqual(ws.sent[0]["type"], "pong")

    def test_handle_command_unknown(self) -> None:
        ws = _FakeWebSocket()
        asyncio.run(scope_server.handle_command(ws, {"type": "nope"}))
        self.assertEqual(ws.sent[0]["type"], "error")
        self.assertIn("Unknown command", ws.sent[0]["msg"])

    def test_stream_data_emits_samples(self) -> None:
        ws = _FakeWebSocket()
        old_device = scope_server.device
        scope_server.device = _FakeDevice()
        try:
            asyncio.run(scope_server.stream_data(ws, {"rate": 440, "mode": "roll"}))
        finally:
            scope_server.device = old_device

        sample_msgs = [m for m in ws.sent if m.get("type") == "samples"]
        self.assertEqual(len(sample_msgs), 3)
        self.assertEqual(sample_msgs[0]["sample_num"], 0)
        self.assertEqual(sample_msgs[1]["sample_num"], 1)
        self.assertIn("0", sample_msgs[1]["channels"])


if __name__ == "__main__":
    unittest.main()
