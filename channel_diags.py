#!/usr/bin/env python3
"""
Channel diagnostics for Hantek 1008C.

Characterizes connected hardware:
- Measures DC level per channel
- Detects test signal frequencies (FFT)
- Identifies connected/shorted channels (correlation)
- Reports crosstalk and noise floor

Usage:
  python channel_diags.py [--rate 440] [--samples 1000] [--output .tmp/logs/diags.json]
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from hantek1008 import Hantek1008

LOG = logging.getLogger("channel_diags")


def capture_samples(device: Hantek1008, rate: float, num_samples: int) -> Dict[int, List[float]]:
    """Capture voltage samples from all channels using roll mode."""
    LOG.info(f"Capturing {num_samples} samples at {rate} Sa/s...")

    channels_data = {i: [] for i in range(8)}

    try:
        for frame in device.request_samples_roll_mode(sampling_rate=int(rate), mode="volt"):
            if not frame:
                continue

            # Frame is Dict[channel_id, List[volts]]; append row-wise until target reached.
            frame_len = len(next(iter(frame.values())))
            for idx in range(frame_len):
                if len(channels_data[0]) >= num_samples:
                    break

                for ch in range(8):
                    channels_data[ch].append(float(frame[ch][idx]))

            if len(channels_data[0]) >= num_samples:
                break

            if len(channels_data[0]) % 100 == 0:
                LOG.debug(f"  ... {len(channels_data[0])}/{num_samples} samples")

    finally:
        device.close()

    return channels_data


def analyze_dc_level(data: Dict[int, List[float]]) -> Dict[int, float]:
    """Calculate mean voltage (DC level) for each channel."""
    return {ch: float(np.mean(samples)) for ch, samples in data.items()}


def analyze_noise(data: Dict[int, List[float]]) -> Dict[int, float]:
    """Calculate RMS noise (standard deviation) for each channel."""
    return {ch: float(np.std(samples)) for ch, samples in data.items()}


def analyze_peak_to_peak(data: Dict[int, List[float]]) -> Dict[int, float]:
    """Calculate peak-to-peak voltage for each channel."""
    return {
        ch: float(np.max(samples) - np.min(samples))
        for ch, samples in data.items()
    }


def detect_signal_frequency(samples: List[float], rate: float, top_n: int = 3) -> List[Tuple[float, float]]:
    """
    Detect dominant frequencies via FFT.
    
    Returns list of (frequency_hz, amplitude) tuples, sorted by amplitude (descending).
    """
    if len(samples) < 4:
        return []
    
    # Zero-mean and window the signal
    windowed = np.array(samples) * np.hanning(len(samples))
    
    # FFT
    fft = np.fft.fft(windowed)
    freqs = np.fft.fftfreq(len(windowed), 1 / rate)
    magnitudes = np.abs(fft) / len(fft)
    
    # Only positive frequencies
    positive_idx = freqs > 0
    freqs = freqs[positive_idx]
    magnitudes = magnitudes[positive_idx]
    
    # Find peaks
    peaks = []
    for idx in np.argsort(magnitudes)[-top_n:]:
        if magnitudes[idx] > 1e-6:  # noise floor
            peaks.append((float(freqs[idx]), float(magnitudes[idx])))
    
    return sorted(peaks, key=lambda x: x[1], reverse=True)


def analyze_frequencies(data: Dict[int, List[float]], rate: float) -> Dict[int, List[Tuple[float, float]]]:
    """Detect dominant frequencies for each channel."""
    result = {}
    for ch, samples in data.items():
        peaks = detect_signal_frequency(samples, rate, top_n=3)
        result[ch] = [(f, a) for f, a in peaks if a > 1e-4]  # filter noise
    return result


def analyze_correlation(data: Dict[int, List[float]]) -> Dict[Tuple[int, int], float]:
    """
    Calculate correlation between channel pairs.
    
    High correlation (>0.8) suggests channels are shorted or very close.
    Returns {(ch1, ch2): correlation_coefficient}.
    """
    result = {}
    
    for ch1 in range(8):
        for ch2 in range(ch1 + 1, 8):
            samples1 = np.array(data[ch1])
            samples2 = np.array(data[ch2])
            
            # Normalize
            if len(samples1) > 1 and len(samples2) > 1:
                s1_norm = (samples1 - np.mean(samples1)) / (np.std(samples1) + 1e-10)
                s2_norm = (samples2 - np.mean(samples2)) / (np.std(samples2) + 1e-10)
                
                # Pearson correlation
                corr = float(np.mean(s1_norm * s2_norm))
                
                if abs(corr) > 0.3:  # only report significant correlations
                    result[(ch1, ch2)] = corr
    
    return result


def analyze_channels(data: Dict[int, List[float]], rate: float) -> Dict:
    """Run full channel analysis."""
    LOG.info("Analyzing channels...")
    
    dc_levels = analyze_dc_level(data)
    noise = analyze_noise(data)
    p2p = analyze_peak_to_peak(data)
    frequencies = analyze_frequencies(data, rate)
    correlations = analyze_correlation(data)
    
    # Characterize each channel
    channels = {}
    for ch in range(8):
        ch_type = "unknown"
        details = []
        
        # Classify channel
        if noise[ch] < 0.01:
            ch_type = "grounded"
            details.append(f"Low noise ({noise[ch]:.3f}V)")
        elif frequencies[ch]:
            ch_type = "signal"
            freq_str = ", ".join(
                f"{f:.1f}Hz ({a:.3f}V)"
                for f, a in frequencies[ch][:2]
            )
            details.append(f"Signal: {freq_str}")
        elif p2p[ch] > 0.5:
            ch_type = "analog"
            details.append(f"Analog signal (p2p={p2p[ch]:.2f}V)")
        elif abs(dc_levels[ch]) > 0.05:
            ch_type = "dc_offset"
            details.append(f"DC offset={dc_levels[ch]:.2f}V")
        else:
            ch_type = "quiet"
            details.append(f"Quiet (<10mV)")
        
        channels[ch] = {
            "type": ch_type,
            "dc_level_v": round(dc_levels[ch], 4),
            "noise_rms_v": round(noise[ch], 4),
            "peak_to_peak_v": round(p2p[ch], 4),
            "signal_frequencies": [(round(f, 1), round(a, 4)) for f, a in frequencies[ch]],
            "details": details,
        }
    
    # Identify connected pairs
    connected = []
    for (ch1, ch2), corr in sorted(correlations.items(), key=lambda x: abs(x[1]), reverse=True):
        if abs(corr) > 0.7:
            connected.append({
                "channels": [ch1, ch2],
                "correlation": round(corr, 3),
                "status": "shorted" if corr > 0.95 else "cross-coupled",
            })
    
    return {
        "channels": channels,
        "connected_pairs": connected,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Hantek 1008C channel diagnostics")
    parser.add_argument("--rate", type=float, default=440, help="Sampling rate (Sa/s)")
    parser.add_argument("--samples", type=int, default=1000, help="Number of samples to capture")
    parser.add_argument("--output", type=str, default=".tmp/logs/channel_diags.json", help="Output JSON file")
    parser.add_argument("-v", "--verbose", action="store_true", help="Debug logging")
    
    args = parser.parse_args()
    
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s"
    )
    
    # Connect device
    try:
        device = Hantek1008()
        device.connect()
        device.init()
        LOG.info(
            "Connected to device: active_channels=%s vscales=%s",
            device.get_active_channels(),
            device.get_vscales(),
        )
    except Exception as e:
        LOG.error(f"Failed to connect device: {e}")
        sys.exit(1)
    
    try:
        # Capture data
        raw_data = capture_samples(device, args.rate, args.samples)
        
        # Analyze
        result = analyze_channels(raw_data, args.rate)
        
        # Save results
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2)
        
        LOG.info(f"Results saved to {output_path}")
        
        # Print summary
        print("\n" + "="*60)
        print("CHANNEL DIAGNOSTICS SUMMARY")
        print("="*60)
        
        for ch in range(8):
            ch_info = result["channels"][ch]
            print(f"\nCH{ch+1}: {ch_info['type'].upper()}")
            print(f"  DC Level:  {ch_info['dc_level_v']:+.3f}V")
            print(f"  Noise RMS: {ch_info['noise_rms_v']:.4f}V")
            print(f"  Peak-Peak: {ch_info['peak_to_peak_v']:.2f}V")
            if ch_info["signal_frequencies"]:
                for freq, amp in ch_info["signal_frequencies"]:
                    print(f"  Signal:    {freq:.1f}Hz ({amp:.4f}V)")
        
        if result["connected_pairs"]:
            print("\n" + "-"*60)
            print("CONNECTED PAIRS (possible shorts/cross-coupling):")
            for pair in result["connected_pairs"]:
                print(f"  CH{pair['channels'][0]+1} <-> CH{pair['channels'][1]+1}: "
                      f"correlation={pair['correlation']} ({pair['status']})")
        
        print("\n" + "="*60 + "\n")
        
        return 0
    
    except Exception as e:
        LOG.error(f"Analysis failed: {e}", exc_info=args.verbose)
        return 1


if __name__ == "__main__":
    sys.exit(main())
