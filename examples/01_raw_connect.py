#!/usr/bin/env python3
"""
Example 01 — Raw connect + single sample row (roll mode)

The simplest possible usage: connect, read one row of ADC values, disconnect.
ADC is 12-bit; midpoint 2048 = 0 V at any vscale.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hantek1008 import Hantek1008Raw

dev = Hantek1008Raw()
dev.connect()
dev.init()

print(f"Channels : {dev.channel_count()}")
print(f"Active   : {dev.get_active_channels()}")
print(f"Vscales  : {dev.get_vscales()} V/div")

# roll-mode generator — consume the first row
row = next(dev.request_samples_roll_mode_single_row())
# row is {channel_id: raw_adc_int, ...}
print("\nRaw ADC values (12-bit, 2048 = 0 V):")
for ch_id, raw in sorted(row.items()):
    volts = (raw - 2048) / 2048 * 5.0   # rough ±5V estimate at 1 V/div
    print(f"  CH{ch_id+1}: {raw:4d}  ({volts:+.3f} V approx)")

dev.close()
