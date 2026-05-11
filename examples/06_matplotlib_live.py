#!/usr/bin/env python3
"""
Example 06 — Live matplotlib plot (burst mode)

Captures waveforms in burst mode and displays them with matplotlib.
Requires: pip install matplotlib

Derived from vadter/Hantek1008C hantek_matplotlib.py.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import matplotlib.pyplot as plt
import matplotlib.animation as animation
import numpy as np

from hantek1008 import Hantek1008Raw

NS_PER_DIV = 500_000   # 500 µs/div
VSCALE     = 1.0       # V/div
CHANNELS   = list(range(8))

COLORS = ['#e74c3c', '#2ecc71', '#3498db', '#f39c12',
          '#9b59b6', '#1abc9c', '#e67e22', '#95a5a6']

dev = Hantek1008Raw(
    ns_per_div=NS_PER_DIV,
    vertical_scale_factor=VSCALE,
    active_channels=CHANNELS,
)
dev.connect()
dev.init()

zero_offsets = dev.get_zero_offsets()
vscale = VSCALE

def raw_to_volts(raw_list, ch_id):
    zo = zero_offsets[vscale][ch_id] if zero_offsets else 2048
    return [(r - zo) / 204.8 * vscale for r in raw_list]

# estimate sample count from a first capture
first_frame = dev.request_samples_burst_mode()
n_samples = len(next(iter(first_frame.values())))
t_us = np.linspace(0, NS_PER_DIV * 10 / 1000, n_samples)  # µs axis

fig, axes = plt.subplots(len(CHANNELS), 1, figsize=(10, 8), sharex=True)
fig.suptitle("Hantek 1008C — Live (burst mode)  Ctrl+C to quit")
lines = []
for i, ax in enumerate(axes):
    line, = ax.plot(t_us, np.zeros(n_samples), color=COLORS[i], linewidth=0.8)
    ax.set_ylabel(f"CH{CHANNELS[i]+1}\n(V)", fontsize=7, rotation=0, labelpad=28)
    ax.set_ylim(-VSCALE * 6, VSCALE * 6)
    ax.axhline(0, color='gray', linewidth=0.4, linestyle='--')
    ax.grid(True, linewidth=0.3)
    lines.append(line)
axes[-1].set_xlabel("Time (µs)")
plt.tight_layout()

_current_frame = [first_frame]

def update(_):
    try:
        _current_frame[0] = dev.request_samples_burst_mode()
    except RuntimeError:
        return lines  # trigger timeout — keep last frame
    frame = _current_frame[0]
    for i, ch_id in enumerate(CHANNELS):
        volts = raw_to_volts(frame[ch_id], ch_id)
        lines[i].set_ydata(volts)
    return lines

ani = animation.FuncAnimation(fig, update, interval=50, blit=True, cache_frame_data=False)

try:
    plt.show()
except KeyboardInterrupt:
    pass
finally:
    dev.close()
    print("Device closed.")
