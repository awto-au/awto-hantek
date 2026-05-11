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

    # Abbreviated sample rate self-test (5 seconds)
    TEST_RATE = 440
    TEST_DURATION = 5.0
    print(f"\nSelf-test: measuring actual sample rate for {TEST_DURATION:.0f}s at {TEST_RATE} Sa/s…", end="", flush=True)
    count = 0
    t_start = time.monotonic()
    try:
        for _ in dev.request_samples_roll_mode_single_row(sampling_rate=TEST_RATE):
            count += 1
            if time.monotonic() - t_start >= TEST_DURATION:
                break
    except Exception:
        pass
    elapsed = time.monotonic() - t_start
    measured = count / elapsed if elapsed > 0 else 0.0
    deviation = (measured - TEST_RATE) / TEST_RATE * 100 if TEST_RATE > 0 else 0.0
    sign = "+" if deviation >= 0 else ""
    status = "PASS" if abs(deviation) <= 10 else ("WARN" if abs(deviation) <= 20 else "FAIL")
    print(f" done.\nSelf-test: {measured:.1f} Sa/s measured  |  expected {TEST_RATE} Sa/s  |  {sign}{deviation:.1f}%  |  [{status}]")

    dev.close()
    print("OK — device closed.")


# ---------------------------------------------------------------------------
# subcommand: info
# ---------------------------------------------------------------------------

def cmd_info(args: argparse.Namespace) -> None:
    """Display comprehensive device info, capabilities, and performance baseline."""
    from hantek1008 import Hantek1008Raw

    print("=" * 70)
    print("HANTEK 1008C — Device Information")
    print("=" * 70)
    
    dev = Hantek1008Raw()
    dev.connect()
    dev.init()
    
    print("\n--- Hardware Capabilities ---")
    print(f"Device            : Hantek 1008C USB Oscilloscope")
    print(f"Channels          : {dev.channel_count()} input channels (all independent)")
    print(f"Resolution        : 12-bit ADC")
    print(f"Max sample rate   : 440 Sa/s per channel (simultaneous on all 8)")
    print(f"Storage           : Continuous streaming mode (roll-mode)")
    
    print("\n--- Channel Configuration ---")
    print(f"Active channels   : {[c + 1 for c in dev.get_active_channels()]}")
    print(f"Voltage ranges    : ±2.5V (software selectable)")
    print(f"V/div options     : {dev.valid_vscale_factors()} V/div")
    print(f"Input coupling    : DC")
    print(f"Impedance         : High (>1MΩ)")
    
    print("\n--- Sampling Rates (Roll Mode) ---")
    valid_rates = dev.valid_roll_mode_sampling_rates()
    for rate in valid_rates:
        period_us = (1.0 / rate) * 1e6 if rate > 0 else float('inf')
        print(f"  {rate:6.3f} Sa/s  →  {period_us:8.1f} µs per sample")
    
    print("\n--- Triggering (Burst Mode) ---")
    print(f"Trigger channels  : 1-8 (any channel can trigger capture)")
    print(f"Trigger slopes    : Rising or Falling edge")
    print(f"Trigger level     : 0-4095 ADC counts (12-bit range)")
    print(f"Capture depth     : 500 samples per channel")
    print(f"Timebase (ns/div) : 200ns to 5ms per division (6 options)")
    print(f"Pre-trigger       : Configurable (0-500 samples)")
    
    print("\n--- USB Interface ---")
    print(f"USB spec          : USB 2.0 Full-Speed")
    print(f"Max bandwidth     : ~1.5 MB/s (practical)")
    print(f"Endpoint type     : Bulk IN/OUT")
    print(f"Packet size       : 64 bytes")
    
    print("\n--- Performance Baseline ---")
    print("Roll Mode (all 8 channels, continuous streaming):")
    print("  USB loop: ping → 0xc7 poll → 0xc8 64-byte read, repeat")
    print("  440 Sa/s × 8 ch × 2 B = 7.0 KB/s  →  0.5% of 1.5 MB/s USB cap")
    print("  220 Sa/s × 8 ch × 2 B = 3.5 KB/s  →  0.2% of 1.5 MB/s USB cap")
    print("  Poll round-trip latency (~2.5 ms) dominates throughput, not ADC speed")
    print("  +9th mystery channel (const ~1742) adds ~11% bandwidth overhead")
    print("\nBurst Mode (triggered, single-window capture):")
    print("  Fast-fixed  (ns/div ≤ 100 µs, IDs 0x00-0x0F): up to ~2.4 MSa/s @ 1 ch")
    print("  Slow-burst  (ns/div ≥ 200 µs, IDs 0x10-0x19): floor ~800 kSa/s (1250 ns/sample)")
    print("  Buffer: 4000 shorts total; per channel = 4000 / active_channels")
    print("  Trigger: edge-detect on any channel; pre-trigger depth configurable")
    
    print("\n--- Supported Modes ---")
    print("• Roll mode     : Continuous streaming at 1-440 Sa/s")
    print("• Burst mode    : Triggered single captures")
    print("• CSV export    : Log data to file")
    print("• Waveform gen  : Drive built-in generator")
    print("• Live plotting : Real-time matplotlib display")
    print("• WebSocket     : Remote scope via scope_server.py")
    
    dev.close()
    print("\n" + "=" * 70)
    print("For detailed usage, see: hantek <mode> --help")
    print("=" * 70)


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

def _burst_stats(samples: list[int], zero_offset: float, vscale: float) -> dict:
    """Compute per-channel statistics from a raw ADC burst frame."""
    import math
    n = len(samples)
    mn, mx = min(samples), max(samples)
    mean = sum(samples) / n
    stdev = math.sqrt(sum((s - mean) ** 2 for s in samples) / n) if n > 1 else 0.0
    # ADC counts → volts: (adc - zero_offset) / 204.8 * vscale
    def to_v(adc: int) -> float:
        return (adc - zero_offset) / 204.8 * vscale
    return {
        "n": n, "min": mn, "max": mx, "mean": mean, "stdev": stdev,
        "vpp": to_v(mx) - to_v(mn),
        "mean_v": to_v(mean),
        "stdev_v": stdev / 204.8 * vscale,
    }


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

    fast_fixed = args.ns_per_div <= 100_000
    mode_label = "fast-fixed" if fast_fixed else "slow-burst"
    us_per_div = args.ns_per_div / 1_000
    print(
        f"Burst mode  [{mode_label}]  {us_per_div:.0f} µs/div  "
        f"trigger=CH{args.trigger_ch} {args.slope}@{args.trigger_level}  "
        f"vscale={args.vscale} V/div  captures={args.captures}"
    )

    zero_offsets = dev.get_zero_offsets()
    vscale = args.vscale

    # Accumulate per-channel running min/max/sum for cross-capture summary
    acc: dict[int, dict] = {}

    for i in range(args.captures):
        try:
            frame = dev.request_samples_burst_mode()
        except KeyboardInterrupt:
            print("\nStopped.")
            break

        n_samples = len(next(iter(frame.values())))
        print(f"\n── Capture {i + 1} / {args.captures}  ({n_samples} samples/channel) ──")
        print(f"  {'CH':>4}  {'Samples':>7}  {'Min':>6}  {'Max':>6}  {'Avg':>7}  {'Stdev':>6}  {'Vpp':>7}  {'Mean V':>8}")
        print(f"  {'':>4}  {'':>7}  {'(ADC)':>6}  {'(ADC)':>6}  {'(ADC)':>7}  {'(ADC)':>6}  {'(V)':>7}  {'(V)':>8}")
        print("  " + "-" * 64)

        for ch_id in sorted(frame):
            s = frame[ch_id]
            zo = (zero_offsets or {}).get(vscale, {})
            zo_val = zo[ch_id] if isinstance(zo, dict) and ch_id in zo else 2048.0
            st = _burst_stats(s, zo_val, vscale)
            print(
                f"  CH{ch_id + 1:>1}  {st['n']:>7d}  {st['min']:>6d}  {st['max']:>6d}  "
                f"{st['mean']:>7.1f}  {st['stdev']:>6.1f}  {st['vpp']:>+7.4f}  {st['mean_v']:>+8.4f}"
            )

            # Accumulate for summary
            if ch_id not in acc:
                acc[ch_id] = {"min": st["min"], "max": st["max"], "mean_sum": 0.0, "vpp_sum": 0.0, "n": 0}
            acc[ch_id]["min"] = min(acc[ch_id]["min"], st["min"])
            acc[ch_id]["max"] = max(acc[ch_id]["max"], st["max"])
            acc[ch_id]["mean_sum"] += st["mean"]
            acc[ch_id]["vpp_sum"] += st["vpp"]
            acc[ch_id]["n"] += 1

    # Cross-capture summary
    if len(acc) > 0 and args.captures > 1:
        print(f"\n── Summary over {args.captures} captures ──")
        print(f"  {'CH':>4}  {'Min ever':>8}  {'Max ever':>8}  {'Avg mean':>9}  {'Avg Vpp':>8}")
        print(f"  {'':>4}  {'(ADC)':>8}  {'(ADC)':>8}  {'(ADC)':>9}  {'(V)':>8}")
        print("  " + "-" * 46)
        for ch_id in sorted(acc):
            a = acc[ch_id]
            avg_mean = a["mean_sum"] / a["n"]
            avg_vpp = a["vpp_sum"] / a["n"]
            print(f"  CH{ch_id + 1:>1}  {a['min']:>8d}  {a['max']:>8d}  {avg_mean:>9.1f}  {avg_vpp:>+8.4f}")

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

    # --- info ---
    sub.add_parser("info", help="Display comprehensive device info and performance baseline")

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
        "info": cmd_info,
        "roll": cmd_roll,
        "burst": cmd_burst,
        "csv": cmd_csv,
        "wavegen": cmd_wavegen,
        "live": cmd_live,
    }
    dispatch[args.mode](args)


if __name__ == "__main__":
    main()
