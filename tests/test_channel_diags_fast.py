import math
import unittest

import numpy as np

import channel_diags


class TestChannelDiagsFast(unittest.TestCase):
    def test_detect_signal_frequency_finds_sine_peak(self) -> None:
        rate = 1000.0
        freq = 50.0
        n = 2048
        t = np.arange(n) / rate
        samples = np.sin(2 * math.pi * freq * t).tolist()

        peaks = channel_diags.detect_signal_frequency(samples, rate, top_n=5)

        self.assertTrue(peaks)
        best_freq = peaks[0][0]
        self.assertAlmostEqual(best_freq, freq, delta=2.0)

    def test_analyze_correlation_detects_connected_pair(self) -> None:
        n = 1000
        base = np.sin(np.linspace(0, 20, n))
        noise = np.random.default_rng(42).normal(0.0, 0.01, size=n)

        data = {i: noise.tolist() for i in range(8)}
        data[2] = (base + noise).tolist()
        data[3] = (base + noise * 0.2).tolist()

        corrs = channel_diags.analyze_correlation(data)

        self.assertIn((2, 3), corrs)
        self.assertGreater(corrs[(2, 3)], 0.9)

    def test_analyze_channels_marks_signal(self) -> None:
        rate = 440.0
        n = 1200
        t = np.arange(n) / rate
        sig = (1.0 + 1.0 * np.sin(2 * math.pi * 110.0 * t)).tolist()
        quiet = (np.random.default_rng(1).normal(0.0, 0.003, size=n)).tolist()

        data = {i: quiet[:] for i in range(8)}
        data[2] = sig

        result = channel_diags.analyze_channels(data, rate)

        self.assertEqual(result["channels"][2]["type"], "signal")
        self.assertEqual(result["channels"][0]["type"], "grounded")


if __name__ == "__main__":
    unittest.main()
