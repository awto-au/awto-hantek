# awto-hantek-1008c

Research and tooling workspace for the Hantek 1008C 8-channel USB oscilloscope on Linux.

---

## Device identification

- USB VID/PID: `0783:5725`  
- Linux misreports it as "C3PO YDJ-2088 / YDJ-2088" — this is normal
- dmesg shows it as: `idVendor=0783, idProduct=5725, bcdDevice=2.00`

---

## Reference code

All third-party repos are cloned into `reference/` for read-only study.

| Folder | Origin | Notes |
|---|---|---|
| `reference/hantek1008py/` | mfg92/hantek1008py | Best Python driver, 8-ch, CSV export. Most stars. |
| `reference/Hantek1008C/` | vadter/Hantek1008C | Python libusb driver + udev rule |
| `reference/hantek1008c-linux-gui/` | LyndonTate/hantek1008c-linux-gui | Open-source Linux GUI (PyQt) |
| `reference/hantek1008c-ruslang/` | s-chivikov/hantek1008c-ruslang | Russian translation of stock SW only |
| `reference/hantek-1008c-firmware-help-please---wiki-section/` | irocz89 | Empty repo |

---

## Setup

### 1. USB permissions (udev rule)

The device node defaults to `root:root`. Install the udev rule so non-root users can access it:

```bash
sudo cp reference/Hantek1008C/60-hantek-1008C.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger --attr-match=idVendor=0783
# then replug the device — or temporarily:
sudo chmod 0666 /dev/bus/usb/001/<devnum>
```

Rule content:
```
ACTION=="add", SUBSYSTEM=="usb", ATTRS{idVendor}=="0783", ATTR{idProduct}=="5725", MODE="0666"
```

### 2. Python dependencies

```bash
pip install pyusb
# optional — only needed for hantek1008py full class:
pip install overrides
```

`pyusb 1.3.1` works. The `overrides` package is optional; `hantek1008py` has a built-in fallback.

#### Fix 1: `overrides` fallback broken on Python 3.14

`hantek1008py/hantek1008.py` fallback dummy decorator didn't handle bare `@overrides` (no args).
Patched line ~20:

```python
# before
def overrides(**kwargs):
    def overrides_helper(method):
        return method
    return overrides_helper

# after
def overrides(method=None, **kwargs):
    if method is not None:
        return method
    def overrides_helper(method):
        return method
    return overrides_helper
```

#### Fix 2: `_init3()` hardcoded unit-specific calibration asserts

`_init3()` had `assert` checks comparing USB responses to hardcoded hex strings captured
from the original developer's specific unit. These responses differ per device.
Removed all 4 asserts in `_init3` (responses to commands `0xe5`, `0xf7`, `0xf8`, `0xfa`).

#### Correct init sequence

`Hantek1008Raw()` only sets up the object — does **not** connect.
Must call `connect()` then `init()` separately:

```python
dev = Hantek1008Raw()
dev.connect()   # opens USB, finds endpoints
dev.init()      # sends calibration/init commands to firmware
```

---

## Connection attempts

### hantek1008py (mfg92) — ✅ WORKING

```python
import sys
sys.path.insert(0, 'hantek1008py')
from hantek1008 import Hantek1008Raw

dev = Hantek1008Raw()
dev.connect()
dev.init()

# Read one row of raw ADC samples (roll mode)
gen = dev.request_samples_roll_mode_single_row()
row = next(gen)  # dict: {channel_id: raw_adc_int, ...}
print(row)
# → {0: 2048, 1: 2043, 2: 2047, 3: 2047, 4: 2059, 5: 2051, 6: 2049, 7: 2038}

dev.close()
```

- Returns a `dict` of `{channel_id (0-7): raw_ADC_value (int)}`
- 12-bit ADC, midpoint 2048 = 0 V at 1.0 V/div scale
- All 8 channels active, vscale 1.0 V/div by default

### sigrok / sigrok-cli — ❌ not supported

`sigrok-cli` is installed (`/usr/bin/sigrok-cli`) but does **not** list a `hantek-1008` driver:

```
hantek-4032l    Hantek 4032L
hantek-6xxx     Hantek 6xxx
hantek-dso      Hantek DSO
```

The Hantek 1008C uses a different USB protocol to the DSO/6xxx lines and is not supported by sigrok upstream.

---

## Status

| Task | Status |
|---|---|
| Device detected on USB (`0783:5725`) | ✅ |
| udev rule installed | ✅ |
| `overrides` fallback patched (Python 3.14 compat) | ✅ |
| Unit-specific calibration asserts removed | ✅ |
| Python driver connects + reads live data | ✅ |
| sigrok support | ❌ not supported upstream |

---

## Development & Testing

### Test output folder

Tests and development scripts write all output to `.tmp/logs/` (automatically created).
The `.tmp/` folder is in `.gitignore` and will not be committed.

```bash
.tmp/
├── logs/
│   ├── test_run.log        # overall test summary
│   ├── test_connect.log    # hantek connect output
│   ├── test_help.log       # --help output
│   └── test_imports.log    # module import checks
```

### Running tests

```bash
./test.sh
```

All test output is captured to `.tmp/logs/` without prompting or requiring a sandbox.

### Live HTML oscilloscope display

A real-time WebSocket-based scope display is available:

**Files:**
- `scope_server.py` — Python WebSocket server that streams live data from Hantek device
- `scope.html` — Interactive oscilloscope UI (grid, waveforms, channel legend, controls)
- `test_scope_server.py` — Automated WebSocket tests (ping/pong, streaming, error handling)
- `test_scope.sh` — Verification script for scope components

**Quick start:**

```bash
# Terminal 1: Start the WebSocket server (requires Hantek device connected)
source .venv-ft/bin/activate
python scope_server.py --port 8765

# Terminal 2: Open the HTML UI
# Option A: Open in VS Code integrated browser
open scope.html

# Option B: Serve locally
python -m http.server 8080
# then visit http://localhost:8080/scope.html
```

**UI features:**
- 8 channels with color legend (click to toggle)
- Real-time waveform rendering with grid
- Sampling rate selector (440, 220, 88, 44, 22 Sa/s)
- Start/Pause/Reset controls
- Live device info display (channels, vscales, sampling rate)
- FPS counter and sample counter

**Testing without device:**

The `test_scope_server.py` script tests WebSocket connectivity, message format, and streaming
(requires the server to be running):

```bash
source .venv-ft/bin/activate
python scope_server.py --port 8765 &
python test_scope_server.py
```

### Project structure

```
project-root/
├── pyproject.toml              # Python package metadata
├── CODING_STYLE.md             # Coding standards (includes dnf-first policy)
├── install.sh                  # uv-based setup script
├── test.sh                     # Non-interactive test runner
├── hantek_cli.py               # Unified CLI (all modes: connect, roll, burst, csv, wavegen, live)
├── scope_server.py             # WebSocket server for live display
├── scope.html                  # Interactive oscilloscope UI
├── test_scope_server.py        # WebSocket tests
├── test_scope.sh               # Scope component verification
├── hantek1008/                 # Python package
│   ├── __init__.py
│   └── driver.py               # USB driver (patched, see above)
├── examples/                   # Reference example scripts
├── reference/                  # Third-party repos (read-only study)
└── .tmp/                       # Test output (ignored by git)
