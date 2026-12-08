# awto-hantek-1008c

Research and tooling workspace for the Hantek 1008C 8-channel USB oscilloscope on Linux.

License: Apache 2.0 (driver is a derivative of Apache-2.0 upstream — see `THIRD_PARTY_NOTICES.md`).

---

## Hardware

- **Device**: Hantek 1008C, 8-channel USB PC oscilloscope
- **USB VID/PID**: `0783:5725`
- **ADC**: 12-bit, midpoint 2048 = 0 V
- **Roll mode**: 440 Sa/s max, all 8 channels simultaneous
- **Burst mode**: up to 2.4 MSa/s, single channel, edge-triggered
- **Vscale**: 3 hardware gain settings — 20 mV/div, 125 mV/div, 1 V/div
- **Waveform generator**: 8-channel, 1-bit DAC per channel, pattern-based
- **Linux note**: misidentified as "C3PO YDJ-2088" — the USB descriptor string in firmware; normal
- **sigrok**: not supported — different USB protocol to Hantek DSO/6xxx lines

---

## Reference code

Third-party repos cloned into `reference/` for read-only study (gitignored).

| Folder | Origin | Notes |
|---|---|---|
| `reference/hantek1008py/` | mfg92/hantek1008py | Upstream driver this repo derives from |
| `reference/Hantek1008C/` | vadter/Hantek1008C | Python libusb driver + udev rule |
| `reference/hantek1008c-linux-gui/` | LyndonTate/hantek1008c-linux-gui | Linux GUI (PyQt) |

---

## Setup

### 1. USB permissions

```bash
sudo cp udev/60-hantek-1008C.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger --attr-match=idVendor=0783
# replug the device — or temporarily:
sudo chmod 0666 /dev/bus/usb/001/<devnum>
```

### 2. Python environment (free-threaded CPython 3.15)

```bash
# Install Python 3.15 free-threaded (Fedora)
sudo dnf install python3.15-freethreading

# Create venv and install deps
python scripts/install.py           # core only
python scripts/install.py --dev     # + matplotlib, numpy, PyQt6
python scripts/install.py --udev    # + udev rule install (sudo)
```

Venv lives at `.venv-ft/`. Activate with `source .venv-ft/bin/activate`.

---

## Quick start

```bash
source .venv-ft/bin/activate

# Start the WebSocket server (device or simulated)
python scope_server.py --port 8766

# Open the UI (new tab in existing browser)
# Navigate to: file:///path/to/awto-hantek/scope.html
# Or serve it:
python -m http.server 8080   # then open http://localhost:8080/scope.html
```

The server auto-falls-back to simulated sine waves if no device is detected.

### CLI

```bash
hantek connect                                # verify device
hantek roll --channels 1 2 --rate 440        # stream to stdout
hantek burst --ns-per-div 500000             # triggered capture
hantek csv -o data.csv --rate 220            # log to CSV
hantek wavegen --pattern 0xFF 0x00           # waveform generator
hantek live                                   # matplotlib live plot
```

### Driver init sequence

```python
from hantek1008 import Hantek1008

dev = Hantek1008()
dev.connect()   # opens USB
dev.init()      # sends calibration commands
row = next(dev.request_samples_roll_mode_single_row(sampling_rate=440, mode="volt"))
# → {0: -0.012, 1: -0.007, ...}  (channel_id: volts)
dev.close()
```

---

## Project structure

```
├── hantek1008/              # Python package
│   ├── driver.py            # USB driver (derived from hantek1008py, Apache 2.0)
│   └── __init__.py
├── scope_server.py          # WebSocket server for scope.html
├── scope.html               # 8-channel browser oscilloscope UI
├── hantek_cli.py            # Unified CLI (connect/roll/burst/csv/wavegen/live)
├── channel_diags.py         # Per-channel noise, DC offset, crosstalk characterisation
├── scope_cli.py             # CLI client for scope_server WebSocket protocol
├── scripts/
│   ├── install.py           # Environment setup (replaces install.sh)
│   ├── test_acquisition.py  # Hardware smoke test: one roll-mode row
│   ├── test_scope.py        # Scope component checks (imports, syntax)
│   ├── test_scope_server.py # WebSocket protocol tests (server must be running)
│   ├── test_usb_direct.py   # USB throughput benchmark
│   └── test_acquisition_stress.py  # Long-duration acquisition stress test
├── tests/                   # pytest fast tests (no hardware required)
├── examples/                # Reference example scripts
├── reference/               # Third-party repos (gitignored, read-only)
├── udev/                    # udev rule for USB device access
└── tmp/                     # Logs and scratch output (gitignored)
```

---

## Tests

```bash
# Fast tests — no hardware, run in CI
python test_runner.py --all
# or
source .venv-ft/bin/activate && python -m pytest tests/ -q

# Hardware smoke test (device required)
python scripts/test_acquisition.py
python scripts/test_acquisition.py --skip-if-missing   # exits 0 when no device

# Scope component checks
python scripts/test_scope.py

# WebSocket tests (scope_server.py must be running on 8766)
python scripts/test_scope_server.py

# Benchmarks (device required)
python scripts/test_usb_direct.py --rate 440 --duration 30
python scripts/test_acquisition_stress.py --rate 440 --duration 30
```

All log output goes to `tmp/logs/`.
