#!/usr/bin/env python3
"""Acquisition smoke test — one roll-mode row from the Hantek, printed per channel.

Usage:
  python scripts/test_acquisition.py [--rate 440] [--skip-if-missing]
"""

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LOG_DIR = REPO / "tmp" / "logs"
LOG_FILE = LOG_DIR / "test_acquisition.log"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--rate", type=int, default=440, help="sample rate Sa/s (default 440)")
    p.add_argument("--skip-if-missing", action="store_true", help="exit 0 instead of 2 when device absent")
    args = p.parse_args()

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # Check no scope_server.py is holding the USB device
    check = subprocess.run(
        ["pgrep", "-f", "scope_server.py --port"],
        capture_output=True, text=True
    )
    if check.returncode == 0:
        msg = "SKIP: scope_server.py is running and holding the USB device." if args.skip_if_missing \
            else "FAILED: scope_server.py is running and holding the USB device.\nStop it before running acquisition smoke tests."
        print(msg)
        LOG_FILE.write_text(msg + "\n")
        return 0 if args.skip_if_missing else 1

    # Run acquisition inline
    code = f"""
import usb.core
from usb.core import USBError
from hantek1008 import Hantek1008
import sys

probe = usb.core.find(idVendor=0x0783, idProduct=0x5725)
if probe is None:
    print("SKIP: Hantek 1008C not detected on USB bus.")
    sys.exit(0 if {int(args.skip_if_missing)} else 2)

device = Hantek1008()
try:
    device.connect()
    device.init()
    row = next(device.request_samples_roll_mode_single_row(sampling_rate={args.rate}, mode="volt"))
    print(f"OK: acquired 1 row at {args.rate} Sa/s")
    for ch in range(8):
        print(f"CH{{ch + 1}} | {{float(row.get(ch, 0.0)):.4f}} V")
except USBError as exc:
    print(f"FAILED: USB error during acquisition: {{exc}}")
    sys.exit(1)
except Exception as exc:
    print(f"FAILED: acquisition error: {{exc}}")
    sys.exit(1)
finally:
    try:
        device.close()
    except Exception:
        pass
"""

    venv_python = REPO / ".venv-ft" / "bin" / "python"
    result = subprocess.run(
        [str(venv_python), "-c", code],
        capture_output=True, text=True,
        cwd=str(REPO),
    )
    output = (result.stdout + result.stderr).strip()
    LOG_FILE.write_text(output + "\n")
    print(output)

    if result.returncode == 2 and args.skip_if_missing:
        return 0
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
