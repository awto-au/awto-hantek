#!/usr/bin/env python3
"""
hantek_cli — unified CLI for the Hantek 1008C USB oscilloscope.

Modes
-----
  connect    Verify the device is reachable and print info.
  roll       Stream continuous roll-mode samples to stdout.
  burst      Triggered burst-mode captures, printed to stdout.
  csv        Log roll-mode samples to a CSV file.
  wavegen    Drive the built-in digital waveform generator.
  live       Live matplotlib plot (burst mode). Requires matplotlib.

Usage examples
--------------
  hantek connect
  hantek roll --channels 1 2 --rate 440
  hantek burst --ns-per-div 500000 --trigger-ch 1 --captures 5
  hantek csv -o data.csv --rate 220 --channels 1 2 3 4
  hantek wavegen --pattern 0xFF 0x00 --speed 300000 --duration 5
  hantek live --ns-per-div 200000 --vscale 1.0
"""

import argparse
import csv
import datetime
import logging
import logging.handlers
import sys
import time
from typing import Any

LOG = logging.getLogger("hantek")
LOG.setLevel(logging.WARNING)
try:
    _h = logging.handlers.SysLogHandler(address="/dev/log")
    _h.ident = "hantek: "
    LOG.addHandler(_h)
except OSError:
    LOG.addHandler(logging.StreamHandler(sys.stderr))


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _open_device(
    active_channels: list[int],
    ns_per_div: int = 500_000,
    vscale: float = 1.0,
    trigger_ch: int = 0,
    trigger_slope: str = "rising",
    trigger_level: int = 2048,
    calibrated: bool = False,
) -> Any:
    """Connect and initialise the device. Returns a Hantek1008Raw/Hantek1008."""
    from hantek1008 import Hantek1008, Hantek1008Raw

    cls = Hantek1008 if calibrated else Hantek1008Raw
    dev = cls(
        ns_per_div=ns_per_div,
        vertical_scale_factor=vscale,
        active_channels=active_channels,
        trigger_channel=trigger_ch,
        trigger_slope=trigger_slope,
        trigger_level=trigger_level,
    )
    dev.connect()
    dev.init()
    return dev


def _channels_arg(raw: list[int]) -> list[int]:
    """Convert 1-based channel numbers from CLI to 0-based IDs."""
    return [c - 1 for c in raw]


# ---------------------------------------------------------------------------
# subcommand: connect
# ---------------------------------------------------------------------------

def cmd_connect(args: argparse.Namespace) -> None:
    """Verify the device is reachable and print info."""
    from hantek1008 import Hantek1008Raw

    dev = Hantek1008Raw()
    dev.connect()
    dev.init()
    print(f"Connected: Hantek 1008C")
    print(f"  Channels      : {dev.channel_count()}")
    print(f"  Active        : {[c + 1 for c in dev.get_active_channels()]}")
    print(f"  Vscales (V/div): {dev.get_vscales()}")
    print(f"  Valid rates   : {dev.valid_roll_mode_sampling_rates()} Sa/s")
    print(f"  Valid vscales : {dev.valid_vscale_factors()} V/div")
    dev.close()
    print("OK — device closed.")


# ---------------------------------------------------------------------------
# subcommand: roll
# ---------------------------------------------------------------------------

def cmd_roll(args: argparse.Namespace) -> None:
    """Stream continuous roll-mode samples to stdout."""
    channels = _channels_arg(args.channels)
    dev = _open_device(active_channels=channels)

    rate = args.rate
    print(f"Roll mode  {rate} Sa/s  channels={args.channels}  (Ctrl+C to stop)")
    header = "  ".join(f"CH{c:>2}" for c in args.channels)
    print(header)
    print("-" * len(header))

    try:
        for row in dev.request_samples_roll_mode_single_row(sampling_rate=rate):
            cols = "  ".join(f"{row[c]:5d}" for c in channels)
            print(cols, flush=True)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        dev.close()


# ---------------------------------------------------------------------------
# subcommand: burst
# ---------------------------------------------------------------------------

def cmd_burst(args: argparse.Namespace) -> None:
    """Triggered burst-mode captures printed to stdout."""
    channels = _channels_arg(args.channels)
    trigger_ch = args.trigger_ch - 1  # 1-based → 0-based

    dev = _open_device(
        active_channels=channels,
        ns_per_div=args.ns_per_div,
        vscale=args.vscale,
        trigger_ch=trigger_ch,
        trigger_slope=args.slope,
        trigger_level=args.trigger_level,
    )

    print(
        f"Burst mode  {args.ns_per_div / 1_000:.0f} µs/div  "
        f"trigger=CH{args.trigger_ch} {args.slope}  captures={args.captures}"
    )

    for i in range(args.captures):
        try:
            frame = dev.request_samples_burst_mode()
        except KeyboardInterrupt:
            print("\nStopped.")
            break
        n = len(next(iter(frame.values())))
        print(f"\nCapture {i + 1}: {n} samples/channel")
        for ch_id in sorted(frame):
            s = frame[ch_id]
            print(
                f"  CH{ch_id + 1}  min={min(s):4d}  max={max(s):4d}"
                f"  avg={sum(s) / len(s):6.1f}"
            )

    dev.close()


# ---------------------------------------------------------------------------
# subcommand: csv
# ---------------------------------------------------------------------------

def cmd_csv(args: argparse.Namespace) -> None:
    """Log roll-mode samples to a CSV file."""
    channels = _channels_arg(args.channels)
    dev = _open_device(active_channels=channels)

    print(
        f"Logging → {args.output!r}  rate={args.rate} Sa/s"
        f"  channels={args.channels}  (Ctrl+C to stop)"
    )

    with open(args.output, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp"] + [f"CH{c}" for c in args.channels])
        row_count = 0
        try:
            for row in dev.request_samples_roll_mode_single_row(sampling_rate=args.rate):
                ts = datetime.datetime.now().isoformat(timespec="microseconds")
                writer.writerow([ts] + [row[c] for c in channels])
                row_count += 1
                if row_count % 100 == 0:
                    f.flush()
                    print(f"\r{row_count} rows written…", end="", flush=True)
        except KeyboardInterrupt:
            print(f"\nStopped. {row_count} rows saved to {args.output!r}")
        finally:
            dev.close()


# ---------------------------------------------------------------------------
# subcommand: wavegen
# ---------------------------------------------------------------------------

def cmd_wavegen(args: argparse.Namespace) -> None:
    """Drive the built-in digital waveform generator."""
    pattern = [int(b, 0) for b in args.pattern]  # supports 0xFF or 255

    dev = _open_device(active_channels=list(range(8)))

    print(f"Waveform generator: speed={args.speed} RPM  pattern={[hex(b) for b in pattern]}")
    dev.set_generator_waveform(pattern)
    dev.set_generator_speed(args.speed)
    dev.set_generator_on(True)
    print(f"Running for {args.duration} s…  (Ctrl+C to abort)")
    try:
        time.sleep(args.duration)
    except KeyboardInterrupt:
        pass
    dev.set_generator_on(False)
    print("Generator OFF.")
    dev.close()


# ---------------------------------------------------------------------------
# subcommand: live
# ---------------------------------------------------------------------------

def cmd_live(args: argparse.Namespace) -> None:
    """Live matplotlib plot (burst mode)."""
    try:
        import matplotlib.animation as animation
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError:
        print("ERROR: matplotlib and numpy required.  pip install matplotlib numpy", file=sys.stderr)
        sys.exit(1)

    channels = _channels_arg(args.channels)
    dev = _open_device(
        active_channels=channels,
        ns_per_div=args.ns_per_div,
        vscale=args.vscale,
    )

    zero_offsets = dev.get_zero_offsets()
    vscale = args.vscale

    def raw_to_volts(raw_list: list[int], ch_id: int) -> list[float]:
        zo = zero_offsets[vscale][ch_id] if zero_offsets else 2048.0
        return [(r - zo) / 204.8 * vscale for r in raw_list]

    first_frame = dev.request_samples_burst_mode()
    n_samples = len(next(iter(first_frame.values())))
    t_us = np.linspace(0, args.ns_per_div * 10 / 1_000, n_samples)

    colors = [
        "#e74c3c", "#2ecc71", "#3498db", "#f39c12",
        "#9b59b6", "#1abc9c", "#e67e22", "#95a5a6",
    ]
    fig, axes = plt.subplots(len(channels), 1, figsize=(10, 2 * len(channels)), sharex=True)
    if len(channels) == 1:
        axes = [axes]
    fig.suptitle(f"Hantek 1008C  {args.ns_per_div / 1_000:.0f} µs/div  {vscale} V/div")

    lines = []
    for i, (ch_id, ax) in enumerate(zip(channels, axes)):
        (line,) = ax.plot(t_us, np.zeros(n_samples), color=colors[i % 8], linewidth=0.8)
        ax.set_ylabel(f"CH{ch_id + 1}\n(V)", fontsize=7, rotation=0, labelpad=28)
        ax.set_ylim(-vscale * 6, vscale * 6)
        ax.axhline(0, color="gray", linewidth=0.4, linestyle="--")
        ax.grid(True, linewidth=0.3)
        lines.append(line)
    axes[-1].set_xlabel("Time (µs)")
    plt.tight_layout()

    _state: dict[str, Any] = {"frame": first_frame}

    def update(_: Any) -> list[Any]:
        try:
            _state["frame"] = dev.request_samples_burst_mode()
        except RuntimeError:
            return lines
        for i, ch_id in enumerate(channels):
            lines[i].set_ydata(raw_to_volts(_state["frame"][ch_id], ch_id))
        return lines

    _ani = animation.FuncAnimation(fig, update, interval=50, blit=True, cache_frame_data=False)

    try:
        plt.show()
    except KeyboardInterrupt:
        pass
    finally:
        dev.close()
        print("Device closed.")


# ---------------------------------------------------------------------------
# argument parser
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    from hantek1008 import Hantek1008Raw

    valid_rates = Hantek1008Raw.valid_roll_mode_sampling_rates()
    valid_vscales = Hantek1008Raw.valid_vscale_factors()

    p = argparse.ArgumentParser(
        prog="hantek",
        description="Hantek 1008C USB oscilloscope — unified CLI",
    )
    p.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging")
    sub = p.add_subparsers(dest="mode", required=True)

    # --- connect ---
    sub.add_parser("connect", help="Verify device is reachable and print info")

    # --- roll ---
    r = sub.add_parser("roll", help="Stream roll-mode samples to stdout")
    r.add_argument(
        "--channels", nargs="+", type=int, default=list(range(1, 9)),
        metavar="N", help="1-based channel numbers (default: all 8)",
    )
    r.add_argument(
        "--rate", type=float, default=440, choices=valid_rates, metavar=str(valid_rates),
        help="Sampling rate in Sa/s per channel (default: 440)",
    )

    # --- burst ---
    b = sub.add_parser("burst", help="Triggered burst captures to stdout")
    b.add_argument(
        "--channels", nargs="+", type=int, default=list(range(1, 9)),
        metavar="N", help="1-based channel numbers (default: all 8)",
    )
    b.add_argument("--ns-per-div", type=int, default=500_000, metavar="NS", help="Timebase ns/div (default: 500000)")
    b.add_argument("--vscale", type=float, default=1.0, choices=valid_vscales, metavar="V", help="V/div (default: 1.0)")
    b.add_argument("--trigger-ch", type=int, default=1, metavar="N", help="Trigger channel 1-based (default: 1)")
    b.add_argument("--slope", choices=["rising", "falling"], default="rising", help="Trigger slope")
    b.add_argument("--trigger-level", type=int, default=2048, metavar="ADC", help="Trigger ADC level 0-4095 (default: 2048)")
    b.add_argument("--captures", type=int, default=3, metavar="N", help="Number of captures (default: 3)")

    # --- csv ---
    c = sub.add_parser("csv", help="Log roll-mode samples to a CSV file")
    c.add_argument("-o", "--output", default="hantek_data.csv", metavar="FILE", help="Output CSV path (default: hantek_data.csv)")
    c.add_argument(
        "--channels", nargs="+", type=int, default=list(range(1, 9)),
        metavar="N", help="1-based channel numbers (default: all 8)",
    )
    c.add_argument(
        "--rate", type=float, default=440, choices=valid_rates, metavar=str(valid_rates),
        help="Sampling rate in Sa/s per channel (default: 440)",
    )

    # --- wavegen ---
    w = sub.add_parser("wavegen", help="Drive the built-in waveform generator")
    w.add_argument(
        "--pattern", nargs="+", default=["0xFF", "0xFF", "0xFF", "0xFF", "0x00", "0x00", "0x00", "0x00"],
        metavar="BYTE", help="Waveform bytes as hex or int (default: square wave)",
    )
    w.add_argument("--speed", type=int, default=300_000, metavar="RPM", help="Generator speed in RPM (default: 300000)")
    w.add_argument("--duration", type=float, default=5.0, metavar="SEC", help="Run time in seconds (default: 5)")

    # --- live ---
    lv = sub.add_parser("live", help="Live matplotlib burst-mode plot")
    lv.add_argument(
        "--channels", nargs="+", type=int, default=list(range(1, 9)),
        metavar="N", help="1-based channel numbers (default: all 8)",
    )
    lv.add_argument("--ns-per-div", type=int, default=500_000, metavar="NS", help="Timebase ns/div (default: 500000)")
    lv.add_argument("--vscale", type=float, default=1.0, choices=valid_vscales, metavar="V", help="V/div (default: 1.0)")

    return p


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------

def main() -> None:
    p = _build_parser()
    args = p.parse_args()

    if args.verbose:
        LOG.setLevel(logging.DEBUG)
        logging.getLogger("hantek1008").setLevel(logging.DEBUG)

    dispatch = {
        "connect": cmd_connect,
        "roll": cmd_roll,
        "burst": cmd_burst,
        "csv": cmd_csv,
        "wavegen": cmd_wavegen,
        "live": cmd_live,
    }
    dispatch[args.mode](args)


if __name__ == "__main__":
    main()
