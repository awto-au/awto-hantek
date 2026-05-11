#!/usr/bin/env python3
"""
Example 04 — CSV export (roll mode)

Continuously samples all 8 channels in roll mode and writes raw ADC
values to a CSV file. Press Ctrl+C to stop.

Usage:
    python3 04_csv_export.py [output.csv] [--rate 440]
"""
import sys, os, csv, argparse, datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hantek1008 import Hantek1008Raw

VALID_RATES = Hantek1008Raw.valid_roll_mode_sampling_rates()

parser = argparse.ArgumentParser(description="Hantek 1008C CSV logger")
parser.add_argument("output", nargs="?", default="hantek_data.csv",
                    help="Output CSV file (default: hantek_data.csv)")
parser.add_argument("--rate", type=float, default=440,
                    choices=VALID_RATES, metavar=str(VALID_RATES),
                    help="Sampling rate in Sa/s per channel")
parser.add_argument("--channels", nargs="+", type=int,
                    default=list(range(8)),
                    help="Channel IDs to record (0-based, default: all 8)")
args = parser.parse_args()

dev = Hantek1008Raw(active_channels=args.channels)
dev.connect()
dev.init()

print(f"Logging to {args.output!r}  rate={args.rate} Sa/s  channels={[c+1 for c in args.channels]}")
print("Press Ctrl+C to stop.\n")

with open(args.output, "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["timestamp"] + [f"CH{c+1}" for c in args.channels])
    row_count = 0
    try:
        for row in dev.request_samples_roll_mode_single_row(sampling_rate=args.rate):
            ts = datetime.datetime.now().isoformat(timespec="microseconds")
            writer.writerow([ts] + [row[c] for c in args.channels])
            row_count += 1
            if row_count % 100 == 0:
                f.flush()
                print(f"\r{row_count} rows written…", end="", flush=True)
    except KeyboardInterrupt:
        print(f"\nStopped. {row_count} rows saved to {args.output!r}")
    finally:
        dev.close()
