#!/usr/bin/env python3
"""Direct USB throughput and latency benchmarking for Hantek 1008C.

Measures per-sample round-trip latency and sustained throughput at each rate.

Usage:
    python scripts/test_usb_direct.py [--rate RATE] [--duration SECONDS] [--channels N]
"""

import sys
import time
import statistics
from pathlib import Path
from typing import Tuple, List

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
LOG_DIR = REPO / "tmp" / "logs"
LOG_FILE = LOG_DIR / "test_usb_direct.log"

from hantek1008 import Hantek1008
import logging

logging.basicConfig(level=logging.WARNING)

class USBBenchmark:
    def __init__(self, channels: int = 8):
        if channels < 1 or channels > 8:
            raise ValueError("channels must be in range 1..8")
        self.device = None
        self.channels = channels
        self.latencies = []
        self.write_latencies = []
        self.read_latencies = []
        self.samples_received = 0
        self.samples_lost = 0
        
    def connect(self):
        """Connect to device and initialize."""
        try:
            active = list(range(self.channels))
            self.device = Hantek1008(active_channels=active)
            self.device.connect()
            self.device.init()
            print(f"Device connected ({self.channels} channels)")
            return True
        except Exception as e:
            print(f"Failed to connect: {e}")
            return False
    
    def measure_latency(self, samples: int = 100) -> Tuple[float, float, float]:
        """Measure per-sample round-trip latency in roll mode.

        Each sample row requires: ping + 0xc7 poll + one or more 0xc8 reads.
        We time each row individually to get min/avg/max.

        Returns: (min_ms, avg_ms, max_ms)
        """
        try:
            print(f"  Measuring {samples} sample round-trips...", end=" ", flush=True)
            sample_times: List[float] = []
            t_prev = time.perf_counter()
            sample_count = 0
            for _row in self.device.request_samples_roll_mode_single_row(sampling_rate=440):
                now = time.perf_counter()
                sample_times.append((now - t_prev) * 1000)  # ms
                t_prev = now
                sample_count += 1
                if sample_count >= samples:
                    break

            if not sample_times:
                print("No samples")
                return (0.0, 0.0, 0.0)

            min_lat = min(sample_times)
            avg_lat = statistics.mean(sample_times)
            max_lat = max(sample_times)
            print(f"Done ({sample_count} samples, avg={avg_lat:.2f}ms)")
            return (min_lat, avg_lat, max_lat)

        except Exception as e:
            print(f"Error: {e}")
            return (0.0, 0.0, 0.0)
    
    def measure_throughput(self, rate: int, duration: int = 10) -> dict:
        """Measure sustained throughput at a specific sample rate.
        
        Args:
            rate: Sample rate in Sa/s (1, 5, 22, 44, 88, 220, 440)
            duration: Test duration in seconds
            
        Returns: dict with metrics (samples_sec, throughput_bytes_sec, efficiency_pct)
        """
        print(f"  Rate {rate:3d} Sa/s for {duration}s:", end=" ", flush=True)
        
        try:
            samples_received = 0
            sample_count = 0
            start = time.perf_counter()
            
            # Run continuous roll-mode acquisition
            for row in self.device.request_samples_roll_mode_single_row(sampling_rate=rate):
                sample_count += 1
                elapsed = time.perf_counter() - start

                if elapsed >= duration:
                    break

                # Each row = 1 sample per channel across active channels
                samples_received += len(row)
            
            elapsed = time.perf_counter() - start
            
            # Theoretical throughput (bytes per second)
            # 12-bit data = 2 bytes per sample
            bytes_per_sample = 2
            channels = self.channels
            
            actual_rate = sample_count / elapsed if elapsed > 0 else 0
            throughput_bytes_sec = (sample_count * channels * bytes_per_sample) / elapsed if elapsed > 0 else 0
            
            # USB 2.0 Full-Speed max: ~12 Mbps = 1.5 MB/s (practical: ~1 MB/s)
            # USB 2.0 High-Speed max: ~480 Mbps = 60 MB/s (practical: ~40 MB/s)
            # Hantek uses FS by default
            usb_fs_max_bytes_sec = 1_500_000  # 1.5 MB/s practical
            efficiency = (throughput_bytes_sec / usb_fs_max_bytes_sec * 100) if usb_fs_max_bytes_sec > 0 else 0
            
            print(f" {actual_rate:.1f} rows/s | {throughput_bytes_sec/1024:.1f} KB/s | {efficiency:.1f}% util")
            
            return {
                "rate": rate,
                "rows_per_sec": actual_rate,
                "bytes_per_sec": throughput_bytes_sec,
                "efficiency_pct": efficiency,
                "duration": elapsed,
                "samples": sample_count
            }
            
        except Exception as e:
            print(f"Error: {e}")
            return {
                "rate": rate,
                "rows_per_sec": 0,
                "bytes_per_sec": 0,
                "efficiency_pct": 0,
                "duration": 0,
                "samples": 0,
                "error": str(e)
            }

    def run_stress_test(self, rate: int = 440, duration: int = 60) -> dict:
        """Run sustained stress test to detect sample loss/jitter.
        
        Args:
            rate: Sample rate in Sa/s
            duration: Test duration in seconds
            
        Returns: dict with loss metrics
        """
        print(f"  Stress test @ {rate} Sa/s for {duration}s:", end=" ", flush=True)
        
        try:
            samples_received = 0
            sample_times = []
            start = time.perf_counter()
            prev_time = start
            
            for row in self.device.request_samples_roll_mode_single_row(sampling_rate=rate):
                now = time.perf_counter()
                sample_times.append(now - prev_time)
                prev_time = now
                samples_received += 1
                
                if now - start >= duration:
                    break
            
            elapsed = time.perf_counter() - start
            
            # Calculate timing jitter
            if sample_times:
                expected_interval = 1.0 / rate
                jitters = [abs(t - expected_interval) for t in sample_times]
                avg_jitter = statistics.mean(jitters)
                max_jitter = max(jitters)
                jitter_pct = (avg_jitter / expected_interval * 100) if expected_interval > 0 else 0
            else:
                avg_jitter = max_jitter = jitter_pct = 0
            
            print(f" {samples_received} samples | jitter {jitter_pct:.2f}% ({max_jitter*1000:.2f}ms max)")
            
            return {
                "rate": rate,
                "duration": elapsed,
                "samples_received": samples_received,
                "avg_jitter_sec": avg_jitter,
                "max_jitter_sec": max_jitter,
                "jitter_pct": jitter_pct
            }
            
        except Exception as e:
            print(f"Error: {e}")
            return {"error": str(e)}

def main():
    import argparse

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    parser = argparse.ArgumentParser(description="USB throughput and latency benchmark for Hantek 1008C")
    parser.add_argument("--rate", type=int, default=440, help="Sample rate (Sa/s)")
    parser.add_argument("--duration", type=int, default=10, help="Test duration (seconds)")
    parser.add_argument("--channels", type=int, default=8, help="Active channels (1-8)")
    parser.add_argument("--stress", action="store_true", help="Run extended stress test (60+ seconds)")

    args = parser.parse_args()

    bench = USBBenchmark(channels=args.channels)

    if not bench.connect():
        sys.exit(1)
    
    print("\n=== USB Direct Benchmark ===\n")
    
    # Latency measurement
    print("Latency Measurement:")
    min_lat, avg_lat, max_lat = bench.measure_latency()
    print(f"  Min: {min_lat:.2f}ms | Avg: {avg_lat:.2f}ms | Max: {max_lat:.2f}ms\n")
    
    # Throughput at various rates
    print(f"Throughput Profile ({args.channels} channels):")
    valid_rates = [int(r) for r in bench.device.valid_roll_mode_sampling_rates() if float(r).is_integer()]
    rates = [r for r in [1, 5, 22, 44, 88, 220, 440] if r in valid_rates]
    if not rates:
        rates = valid_rates
    results = []
    for rate in rates:
        result = bench.measure_throughput(rate, duration=args.duration)
        results.append(result)
    
    print("\n=== Summary ===\n")
    for result in results:
        if "error" not in result:
            print(f"{result['rate']:3d} Sa/s: {result['rows_per_sec']:6.1f} rows/s | "
                  f"{result['bytes_per_sec']/1024:6.1f} KB/s | {result['efficiency_pct']:5.1f}% util")
    
    # Optional stress test
    if args.stress:
        print("\n=== Stress Test (60s) ===\n")
        stress_result = bench.run_stress_test(args.rate, duration=60)
        
        print(f"\nStress: {args.rate} Sa/s x 60s")
        if "error" in stress_result:
            print(f"  Error: {stress_result['error']}")
        else:
            print(f"  Total: {stress_result['samples_received']} rows")
            if stress_result["duration"] > 0:
                print(f"  Rate: {stress_result['samples_received']/stress_result['duration']:.1f} rows/s")
            print(f"  Avg jitter: {stress_result['jitter_pct']:.2f}%")
            print(f"  Max jitter: {stress_result['max_jitter_sec']*1000:.2f} ms")

    if bench.device is not None:
        bench.device.close()

if __name__ == "__main__":
    main()
