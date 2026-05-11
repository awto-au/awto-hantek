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


class _ClosingWebSocket(_FakeWebSocket):
    async def send(self, payload: str) -> None:
        message = json.loads(payload)
        self.sent.append(message)
        if message.get("type") == "self_test_result":
            self.closed = True


class _FakeDevice:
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

    def request_samples_roll_mode_single_row(self, sampling_rate=440):
        rows = [
            {i: 0.0 for i in range(8)},
            {i: 0.01 * (i + 1) for i in range(8)},
            {i: -0.02 * (i + 1) for i in range(8)},
        ]
        for row in rows:
            yield row

    def request_samples_burst_mode(self, mode="volt"):
        # 4 samples per channel — small frame to keep tests fast
        return {i: [0.0, 0.1 * (i + 1), -0.1 * (i + 1), 0.0] for i in range(8)}


class TestScopeServerFast(unittest.TestCase):
    def test_self_test_duration_is_one_second(self) -> None:
        self.assertEqual(scope_server.SELF_TEST_DURATION_SEC, 1.0)

    def test_demo_patterns_include_high_speed(self) -> None:
        self.assertIn("high-speed", scope_server._SimulatedScopeDevice.demo_patterns())

    def test_high_speed_pattern_changes_waveform_shape(self) -> None:
        sine_device = scope_server._SimulatedScopeDevice()
        fast_device = scope_server._SimulatedScopeDevice(pattern="high-speed")

        sine_gen = sine_device.request_samples_roll_mode_single_row()
        fast_gen = fast_device.request_samples_roll_mode_single_row()

        next(sine_gen)
        next(fast_gen)
        sine_row = next(sine_gen)
        fast_row = next(fast_gen)

        self.assertNotAlmostEqual(sine_row[0], fast_row[0], places=3)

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

    def test_stream_data_burst_emits_capture_started(self) -> None:
        ws = _FakeWebSocket()
        old_device = scope_server.device
        scope_server.device = _FakeDevice()
        try:
            asyncio.run(scope_server.stream_data(ws, {
                "mode": "burst",
                "ns_per_div": 500_000,
                "trigger_ch": 1,
                "slope": "rising",
                "trigger_level": 2048,
                "max_captures": 1,
            }))
        finally:
            scope_server.device = old_device

        types_seen = [m.get("type") for m in ws.sent]
        self.assertIn("capture_started", types_seen)

    def test_stream_data_burst_emits_sample_rows(self) -> None:
        ws = _FakeWebSocket()
        old_device = scope_server.device
        scope_server.device = _FakeDevice()
        try:
            asyncio.run(scope_server.stream_data(ws, {
                "mode": "burst",
                "ns_per_div": 500_000,
                "max_captures": 1,
            }))
        finally:
            scope_server.device = old_device

        sample_msgs = [m for m in ws.sent if m.get("type") == "samples"]
        # Fake frame has 4 samples/channel → expect 4 sample messages
        self.assertEqual(len(sample_msgs), 4)
        self.assertEqual(sample_msgs[0]["mode"], "burst")
        self.assertIn("capture_index", sample_msgs[0])
        # capture_size should equal frame length (4)
        self.assertEqual(sample_msgs[0]["capture_size"], 4)

    def test_no_hardware_stream_emits_self_test_result(self) -> None:
        ws = _ClosingWebSocket()
        old_device = scope_server.device
        old_duration = scope_server.SELF_TEST_DURATION_SEC
        scope_server.device = scope_server._SimulatedScopeDevice()
        scope_server.SELF_TEST_DURATION_SEC = 0.0
        try:
            asyncio.run(scope_server.stream_data(ws, {"rate": 440, "mode": "roll"}))
        finally:
            scope_server.device = old_device
            scope_server.SELF_TEST_DURATION_SEC = old_duration

        types_seen = [m.get("type") for m in ws.sent]
        self.assertIn("stream_started", types_seen)
        self.assertIn("samples", types_seen)
        self.assertIn("self_test_result", types_seen)
        self.assertFalse(scope_server._SimulatedScopeDevice().hardware_available)


if __name__ == "__main__":
    unittest.main()
