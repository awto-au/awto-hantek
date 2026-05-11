#!/usr/bin/env python3
"""
Example 05 — Waveform generator output

The Hantek 1008C has a built-in digital waveform generator on its output pins
(separate from the analog inputs). This example programs a square wave.

The waveform is defined as a list of bytes, each byte representing the state
of all 8 digital output pins simultaneously. Bit N in each byte controls pin N.

speed_in_rpm controls how fast the waveform pattern repeats.
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hantek1008 import Hantek1008Raw

SPEED_RPM = 300_000  # waveform speed (pulses/min)
DURATION_SEC = 5     # how long to run the generator

# Square wave: first half all-high (0xFF), second half all-low (0x00)
WAVEFORM = [0xFF, 0xFF, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00]

dev = Hantek1008Raw()
dev.connect()
dev.init()

print(f"Starting waveform generator: {SPEED_RPM} RPM  waveform={[hex(b) for b in WAVEFORM]}")
dev.set_generator_waveform(WAVEFORM)
dev.set_generator_speed(SPEED_RPM)
dev.set_generator_on(True)

print(f"Generator ON — running for {DURATION_SEC} seconds…")
time.sleep(DURATION_SEC)

dev.set_generator_on(False)
print("Generator OFF.")

dev.close()
