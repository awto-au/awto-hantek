#!/usr/bin/env python3
"""
Example 02 — Roll mode (continuous streaming)

Roll mode is for slow signals (≤ 440 Sa/s per channel).
The device continuously streams sample rows. Press Ctrl+C to stop.

Valid sampling rates (Sa/s): 440, 220, 88, 44, 22, 11, 5, 2, 1,
                              0.5, 0.25, 0.125, 0.0625
"""
import sys, os, signal
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hantek1008 import Hantek1008Raw

RATE = 440          # samples/sec/channel
CHANNELS = [0, 1]  # zero-based channel IDs to show (0 = CH1, 1 = CH2 …)

dev = Hantek1008Raw(active_channels=CHANNELS)
dev.connect()
dev.init()

actual_rate = RATE * Hantek1008Raw.actual_sampling_rate_factor(len(CHANNELS))
print(f"Roll mode  @ {RATE} Sa/s requested  ({actual_rate:.0f} Sa/s actual with {len(CHANNELS)} channels)")
print("Press Ctrl+C to stop.\n")

header = "  ".join(f"CH{c+1:>5}" for c in CHANNELS)
print(header)
print("-" * len(header))

try:
    for row in dev.request_samples_roll_mode_single_row(sampling_rate=RATE):
        cols = "  ".join(f"{row[c]:5d}" for c in CHANNELS)
        print(cols, flush=True)
except KeyboardInterrupt:
    print("\nStopped.")
finally:
    dev.close()
