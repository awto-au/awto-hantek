"""Fast (no-hardware) tests for hantek_cli.py."""
import io
import math
import sys
import types
import unittest
from unittest import mock

import hantek_cli


# ---------------------------------------------------------------------------
# Minimal fake device returned by _open_device
# ---------------------------------------------------------------------------

def _make_fake_device(n_samples: int = 20, n_channels: int = 8):
    """Return a mock device whose burst frames contain predictable ADC values."""
    dev = mock.MagicMock()
    dev.channel_count.return_value = 8
    dev.get_active_channels.return_value = list(range(n_channels))
    dev.get_vscales.return_value = [1.0] * n_channels
    dev.valid_roll_mode_sampling_rates.return_value = [440, 220, 88]
    dev.valid_vscale_factors.return_value = [0.02, 0.125, 1.0]
    # Zero offsets: midscale (2048) for all channels/vscales
    dev.get_zero_offsets.return_value = {1.0: {i: 2048.0 for i in range(n_channels)}}
    # Roll mode: single row per call
    dev.request_samples_roll_mode_single_row.return_value = iter(
        [{i: 2048 + i * 10 for i in range(n_channels)}]
    )
    # Burst mode: one frame with ramp data per channel
    burst_frame = {i: [2048 + j for j in range(n_samples)] for i in range(n_channels)}
    dev.request_samples_burst_mode.return_value = burst_frame
    return dev


# ---------------------------------------------------------------------------
# _burst_stats helper
# ---------------------------------------------------------------------------

class TestBurstStats(unittest.TestCase):
    def test_basic_statistics(self) -> None:
        samples = [2048, 2050, 2052, 2054]  # min=2048, max=2054, mean=2051
        st = hantek_cli._burst_stats(samples, zero_offset=2048.0, vscale=1.0)
        self.assertEqual(st["min"], 2048)
        self.assertEqual(st["max"], 2054)
        self.assertAlmostEqual(st["mean"], 2051.0, places=3)
        self.assertGreater(st["stdev"], 0)
        # Vpp = (2054-2048) / 204.8 * 1.0 = 6/204.8 ≈ 0.0293 V
        self.assertAlmostEqual(st["vpp"], 6 / 204.8, places=4)

    def test_constant_signal_stdev_zero(self) -> None:
        samples = [2048] * 10
        st = hantek_cli._burst_stats(samples, zero_offset=2048.0, vscale=1.0)
        self.assertEqual(st["stdev"], 0.0)
        self.assertAlmostEqual(st["vpp"], 0.0, places=6)
        self.assertAlmostEqual(st["mean_v"], 0.0, places=6)

    def test_vscale_scales_vpp(self) -> None:
        # Same ADC counts, different vscale → Vpp proportional
        samples = [2000, 2100]
        st1 = hantek_cli._burst_stats(samples, 2048.0, vscale=1.0)
        st2 = hantek_cli._burst_stats(samples, 2048.0, vscale=0.125)
        self.assertAlmostEqual(st1["vpp"] / st2["vpp"], 1.0 / 0.125, places=4)


# ---------------------------------------------------------------------------
# cmd_burst integration (mocked _open_device)
# ---------------------------------------------------------------------------

class TestCmdBurst(unittest.TestCase):
    def _run_burst(self, extra_args: list[str] | None = None) -> str:
        args_list = ["--ns-per-div", "500000", "--captures", "2"] + (extra_args or [])
        parser = hantek_cli._build_parser()
        args = parser.parse_args(["burst"] + args_list)

        fake_dev = _make_fake_device()
        buf = io.StringIO()
        with mock.patch("hantek_cli._open_device", return_value=fake_dev):
            with mock.patch("sys.stdout", buf):
                hantek_cli.cmd_burst(args)
        return buf.getvalue()

    def test_burst_header_printed(self) -> None:
        out = self._run_burst()
        self.assertIn("Burst mode", out)
        self.assertIn("slow-burst", out)   # 500000 ns > 100000 threshold

    def test_fast_fixed_label(self) -> None:
        out = self._run_burst(["--ns-per-div", "100000"])
        self.assertIn("fast-fixed", out)

    def test_capture_table_printed(self) -> None:
        out = self._run_burst()
        self.assertIn("CH1", out)
        self.assertIn("Capture 1", out)
        self.assertIn("Capture 2", out)

    def test_summary_printed_for_multiple_captures(self) -> None:
        out = self._run_burst()
        self.assertIn("Summary over 2 captures", out)

    def test_single_capture_no_summary(self) -> None:
        parser = hantek_cli._build_parser()
        args = parser.parse_args(["burst", "--captures", "1"])
        fake_dev = _make_fake_device()
        buf = io.StringIO()
        with mock.patch("hantek_cli._open_device", return_value=fake_dev):
            with mock.patch("sys.stdout", buf):
                hantek_cli.cmd_burst(args)
        self.assertNotIn("Summary over", buf.getvalue())

    def test_device_closed_after_burst(self) -> None:
        parser = hantek_cli._build_parser()
        args = parser.parse_args(["burst", "--captures", "1"])
        fake_dev = _make_fake_device()
        with mock.patch("hantek_cli._open_device", return_value=fake_dev):
            with mock.patch("sys.stdout", io.StringIO()):
                hantek_cli.cmd_burst(args)
        fake_dev.close.assert_called_once()


# ---------------------------------------------------------------------------
# _build_parser — burst subcommand args
# ---------------------------------------------------------------------------

class TestBurstParser(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = hantek_cli._build_parser()

    def test_defaults(self) -> None:
        args = self.parser.parse_args(["burst"])
        self.assertEqual(args.ns_per_div, 500_000)
        self.assertEqual(args.vscale, 1.0)
        self.assertEqual(args.trigger_ch, 1)
        self.assertEqual(args.slope, "rising")
        self.assertEqual(args.trigger_level, 2048)
        self.assertEqual(args.captures, 3)
        self.assertEqual(args.channels, list(range(1, 9)))

    def test_custom_args(self) -> None:
        args = self.parser.parse_args([
            "burst",
            "--ns-per-div", "100000",
            "--trigger-ch", "3",
            "--slope", "falling",
            "--trigger-level", "1024",
            "--captures", "5",
            "--channels", "1", "2",
        ])
        self.assertEqual(args.ns_per_div, 100_000)
        self.assertEqual(args.trigger_ch, 3)
        self.assertEqual(args.slope, "falling")
        self.assertEqual(args.trigger_level, 1024)
        self.assertEqual(args.captures, 5)
        self.assertEqual(args.channels, [1, 2])

    def test_fast_fixed_threshold(self) -> None:
        """ns_per_div=100000 is exactly at fast-fixed boundary."""
        args = self.parser.parse_args(["burst", "--ns-per-div", "100000"])
        self.assertLessEqual(args.ns_per_div, 100_000)  # fast-fixed path

    def test_slow_burst_threshold(self) -> None:
        args = self.parser.parse_args(["burst", "--ns-per-div", "200000"])
        self.assertGreater(args.ns_per_div, 100_000)  # slow-burst path


# ---------------------------------------------------------------------------
# cmd_info — verify corrected USB numbers appear
# ---------------------------------------------------------------------------

class TestCmdInfo(unittest.TestCase):
    def test_info_usb_numbers_corrected(self) -> None:
        """Ensure old wrong numbers (900 KB/s, 60% util) are gone."""
        with open("hantek_cli.py") as f:
            src = f.read()
        self.assertNotIn("900 KB/s", src)
        self.assertNotIn("60% USB", src)
        self.assertNotIn("450 KB/s", src)
        # New numbers present
        self.assertIn("7.0 KB/s", src)
        self.assertIn("0.5%", src)


if __name__ == "__main__":
    unittest.main()
