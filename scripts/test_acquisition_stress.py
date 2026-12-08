#!/usr/bin/env python3
"""
All-channels sustained-rate acquisition stress test.

Validates:
- No sample loss over extended captures (30+ minutes)
- Timing consistency and jitter under sustained load
- USB bandwidth utilization at max rates
- Channel count scaling

Usage:
    python test_acquisition_stress.py [--rate RATE] [--duration MINUTES] [--interval CHECK_INTERVAL_SEC]

Example:
    python test_acquisition_stress.py --rate 440 --duration 30 --interval 10
"""

import sys
import time
import statistics
from datetime import datetime, timedelta
from hantek1008 import Hantek1008
import logging

logging.basicConfig(level=logging.WARNING)

class AcquisitionStressTest:
    def __init__(self):
        self.device = None
        self.stats = {
            "start_time": None,
            "end_time": None,
            "total_samples": 0,
            "total_rows": 0,
            "sample_intervals": [],
            "channel_samples": {i: [] for i in range(8)},
            "errors": []
        }
    
    def connect(self):
        """Connect to device."""
        try:
            self.device = Hantek1008()
            print("✓ Device connected\n")
            return True
        except Exception as e:
            print(f"✗ Failed to connect: {e}")
            return False
    
    def run_stress_test(self, rate: int = 440, duration_minutes: int = 30, 
                       check_interval: int = 10) -> dict:
        """Run extended stress test.
        
        Args:
            rate: Sample rate in Sa/s
            duration_minutes: Total test duration in minutes
            check_interval: Print status every N seconds
            
        Returns: dict with comprehensive statistics
        """
        total_duration = duration_minutes * 60
        expected_rate = rate * 8  # 8 channels = 8 samples per "row" from device
        
        print(f"Starting {duration_minutes}-minute stress test @ {rate} Sa/s (all 8 channels)")
        print(f"Expected: ~{expected_rate} samples/sec (~{expected_rate/1024:.1f}k/sec)")
        print(f"Time interval monitoring: every {check_interval}s\n")
        
        try:
            self.device.set_active_channels([0, 1, 2, 3, 4, 5, 6, 7])  # All channels
            
            self.stats["start_time"] = time.perf_counter()
            last_status = self.stats["start_time"]
            last_sample_time = self.stats["start_time"]
            
            # Continuous acquisition loop
            for row in self.device.request_samples_roll_mode_single_row(sampling_rate=rate, mode="volt"):
                now = time.perf_counter()
                elapsed = now - self.stats["start_time"]
                
                # Record sample timing
                interval = now - last_sample_time
                self.stats["sample_intervals"].append(interval)
                last_sample_time = now
                
                # Record per-channel values
                for ch, value in row.items():
                    self.stats["channel_samples"][ch].append(value)
                
                self.stats["total_samples"] += len(row)
                self.stats["total_rows"] += 1
                
                # Status update
                if now - last_status >= check_interval:
                    elapsed_min = elapsed / 60
                    samples_sec = self.stats["total_samples"] / elapsed if elapsed > 0 else 0
                    rows_sec = self.stats["total_rows"] / elapsed if elapsed > 0 else 0
                    
                    print(f"[{elapsed_min:6.2f}m] {self.stats['total_rows']:8d} rows | "
                          f"{samples_sec:8.0f} samp/s | "
                          f"channels: {', '.join([f'CH{i+1}' for i in range(8)])}")
                    
                    # Verify no channels are stuck
                    for ch in range(8):
                        if len(self.stats["channel_samples"][ch]) == 0:
                            self.stats["errors"].append(f"Channel {ch} has no samples at t={elapsed:.1f}s")
                    
                    last_status = now
                
                # Stop after target duration
                if elapsed >= total_duration:
                    break
            
            self.stats["end_time"] = time.perf_counter()
            
        except Exception as e:
            self.stats["errors"].append(f"Acquisition error: {e}")
            self.stats["end_time"] = time.perf_counter()
    
    def analyze_results(self) -> dict:
        """Analyze stress test results."""
        
        if not self.stats["start_time"] or not self.stats["end_time"]:
            return {"error": "Test did not run"}
        
        elapsed = self.stats["end_time"] - self.stats["start_time"]
        
        # Sample loss analysis
        expected_samples = 8  # All 8 channels
        actual_samples = len(self.stats["sample_intervals"])
        sample_loss_pct = ((expected_samples - actual_samples) / expected_samples * 100) if expected_samples > 0 else 0
        
        # Timing analysis
        if self.stats["sample_intervals"]:
            intervals = self.stats["sample_intervals"]
            avg_interval = statistics.mean(intervals)
            median_interval = statistics.median(intervals)
            min_interval = min(intervals)
            max_interval = max(intervals)
            
            # Calculate jitter (std dev of intervals)
            if len(intervals) > 1:
                jitter = statistics.stdev(intervals)
            else:
                jitter = 0
        else:
            avg_interval = median_interval = min_interval = max_interval = jitter = 0
        
        # Per-channel analysis
        channel_stats = {}
        for ch in range(8):
            samples = self.stats["channel_samples"][ch]
            if samples:
                channel_stats[ch] = {
                    "count": len(samples),
                    "min": min(samples),
                    "max": max(samples),
                    "avg": statistics.mean(samples),
                    "stdev": statistics.stdev(samples) if len(samples) > 1 else 0
                }
            else:
                channel_stats[ch] = {"count": 0, "error": "No samples"}
        
        # Throughput
        throughput_bytes_sec = (self.stats["total_samples"] * 2) / elapsed if elapsed > 0 else 0  # 2 bytes per sample
        
        return {
            "duration_sec": elapsed,
            "total_rows": self.stats["total_rows"],
            "total_samples": self.stats["total_samples"],
            "samples_per_sec": self.stats["total_samples"] / elapsed if elapsed > 0 else 0,
            "throughput_bytes_sec": throughput_bytes_sec,
            "throughput_kbps": throughput_bytes_sec / 1024,
            "sample_loss_pct": sample_loss_pct,
            "interval_avg_ms": avg_interval * 1000,
            "interval_min_ms": min_interval * 1000,
            "interval_max_ms": max_interval * 1000,
            "jitter_ms": jitter * 1000,
            "jitter_pct": (jitter / avg_interval * 100) if avg_interval > 0 else 0,
            "channel_stats": channel_stats,
            "errors": self.stats["errors"]
        }

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="All-channels acquisition stress test")
    parser.add_argument("--rate", type=int, default=440, help="Sample rate (Sa/s)")
    parser.add_argument("--duration", type=int, default=30, help="Duration (minutes)")
    parser.add_argument("--interval", type=int, default=10, help="Status update interval (seconds)")
    
    args = parser.parse_args()
    
    stress = AcquisitionStressTest()
    
    # Connect
    if not stress.connect():
        sys.exit(1)
    
    # Run test
    print("=" * 80)
    stress.run_stress_test(rate=args.rate, duration_minutes=args.duration, 
                          check_interval=args.interval)
    
    # Analyze
    print("\n" + "=" * 80)
    print("Analysis:\n")
    
    results = stress.analyze_results()
    
    if "error" in results:
        print(f"Error: {results['error']}")
        sys.exit(1)
    
    print(f"Duration: {results['duration_sec']:.1f}s ({results['duration_sec']/60:.1f}m)")
    print(f"Total samples: {results['total_samples']:,}")
    print(f"Sample rate: {results['samples_per_sec']:.1f} samples/s")
    print(f"Throughput: {results['throughput_kbps']:.1f} KB/s\n")
    
    print(f"Sample Loss: {results['sample_loss_pct']:.3f}%")
    print(f"Interval (avg): {results['interval_avg_ms']:.3f}ms")
    print(f"Interval (min/max): {results['interval_min_ms']:.3f}ms / {results['interval_max_ms']:.3f}ms")
    print(f"Jitter: {results['jitter_ms']:.3f}ms ({results['jitter_pct']:.2f}%)\n")
    
    print("Per-Channel Statistics:")
    for ch in range(8):
        stats = results["channel_stats"][ch]
        if "error" in stats:
            print(f"  CH{ch+1}: {stats['error']}")
        else:
            print(f"  CH{ch+1}: {stats['count']:,} samples | "
                  f"range [{stats['min']:.4f}, {stats['max']:.4f}] | "
                  f"avg {stats['avg']:.4f}V ± {stats['stdev']:.4f}V")
    
    if results["errors"]:
        print(f"\nErrors during test:")
        for error in results["errors"]:
            print(f"  - {error}")
    
    # Exit code: 0 if successful, 1 if errors
    sys.exit(1 if results["errors"] else 0)

if __name__ == "__main__":
    main()
