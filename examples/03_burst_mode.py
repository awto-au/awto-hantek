#!/usr/bin/env python3
"""
Example 03 — Burst mode (triggered capture)

Burst mode captures a fixed window of samples on a trigger edge.
Each call to request_samples_burst_mode() blocks until the trigger fires
and returns a dict {channel_id: [raw_adc_int, ...]} for all active channels.

ns_per_div controls timebase. Valid values follow the pattern (1|2|5) × 10^n:
  10, 20, 50, 100, 200, 500, 1_000, 2_000, 5_000, 10_000, 20_000, 50_000,
  100_000, 200_000, 500_000, 1_000_000, 2_000_000, 5_000_000, ...

Press Ctrl+C to stop after current capture.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hantek1008 import Hantek1008Raw

NS_PER_DIV      = 500_000   # 500 µs/div
VSCALE          = 1.0       # V/div — must be one of: 0.02, 0.125, 1.0
CHANNELS        = list(range(8))  # all 8 channels
TRIGGER_CH      = 0         # trigger on CH1 (zero-based)
TRIGGER_SLOPE   = "rising"
TRIGGER_LEVEL   = 2048      # midscale (0 V)
NUM_CAPTURES    = 3

dev = Hantek1008Raw(
    ns_per_div=NS_PER_DIV,
    vertical_scale_factor=VSCALE,
    active_channels=CHANNELS,
    trigger_channel=TRIGGER_CH,
    trigger_slope=TRIGGER_SLOPE,
    trigger_level=TRIGGER_LEVEL,
)
dev.connect()
dev.init()

print(f"Burst mode — {NS_PER_DIV/1000:.0f} µs/div  trigger CH{TRIGGER_CH+1} {TRIGGER_SLOPE}")
print(f"Zero offsets: {dev.get_zero_offsets()}\n")

for i in range(NUM_CAPTURES):
    try:
        frame = dev.request_samples_burst_mode()
    except KeyboardInterrupt:
        print("\nStopped.")
        break
    n = len(next(iter(frame.values())))
    print(f"Capture {i+1}: {n} samples/channel")
    for ch_id in sorted(frame):
        samples = frame[ch_id]
        mn, mx, avg = min(samples), max(samples), sum(samples) / len(samples)
        print(f"  CH{ch_id+1}  min={mn:4d}  max={mx:4d}  avg={avg:6.1f}")
    print()

dev.close()
