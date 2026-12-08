#!/usr/bin/env python3
"""Set up the awto-hantek-1008c environment with uv.

Requirements:
  uv           -- https://docs.astral.sh/uv/
  python3.15t  -- sudo dnf install python3.15-freethreading  (Fedora)
                  sudo apt install python3.15-nogil           (Debian/Ubuntu PPA)

Usage:
  python scripts/install.py            # core deps only
  python scripts/install.py --dev      # core + dev deps (matplotlib, numpy, PyQt6)
  python scripts/install.py --udev     # also install the udev rule for USB access
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENV = REPO / ".venv-ft"
UDEV_SRC = REPO / "udev" / "60-hantek-1008C.rules"
UDEV_DST = Path("/etc/udev/rules.d/60-hantek-1008C.rules")
PYTHON_BIN = "python3.15t"
PYTHON_FALLBACK = "python3"


def run(cmd: list[str], **kw) -> None:
    subprocess.run(cmd, check=True, **kw)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dev", action="store_true", help="install optional dev deps")
    p.add_argument("--udev", action="store_true", help="install udev rule (requires sudo)")
    args = p.parse_args()

    if not shutil.which("uv"):
        print("ERROR: uv not found.\n  Install: curl -LsSf https://astral.sh/uv/install.sh | sh", file=sys.stderr)
        return 1

    if shutil.which(PYTHON_BIN):
        python = PYTHON_BIN
        result = subprocess.run([python, "--version"], capture_output=True, text=True)
        print(f"python: {result.stdout.strip()}")
    else:
        python = PYTHON_FALLBACK
        print(f"WARNING: {PYTHON_BIN} not found — falling back to {PYTHON_FALLBACK}", file=sys.stderr)
        print(f"  Fedora: sudo dnf install python3.15-freethreading", file=sys.stderr)
        print(f"  Ubuntu: sudo apt install python3.15-nogil", file=sys.stderr)

    uv_ver = subprocess.run(["uv", "--version"], capture_output=True, text=True).stdout.strip()
    print(f"uv: {uv_ver}")

    print(f"\nCreating virtual environment at {VENV} …")
    run(["uv", "venv", "--python", python, "--clear", str(VENV)])

    print("\nInstalling core dependencies …")
    run(["uv", "pip", "install", "--python", str(VENV / "bin" / "python"), "-e", str(REPO)])

    if args.dev:
        print("\nInstalling dev dependencies …")
        run(["sudo", "dnf", "install", "-y",
             "python3-matplotlib", "python3-numpy", "python3-pyqt6", "python3-pyqtgraph"])
        run(["uv", "pip", "install", "--python", str(VENV / "bin" / "python"), "six", "python-dateutil"])

    if args.udev:
        if not UDEV_SRC.exists():
            print(f"ERROR: udev rule not found at {UDEV_SRC}", file=sys.stderr)
            return 1
        print(f"\nInstalling udev rule → {UDEV_DST} (requires sudo) …")
        run(["sudo", "cp", str(UDEV_SRC), str(UDEV_DST)])
        run(["sudo", "udevadm", "control", "--reload-rules"])
        run(["sudo", "udevadm", "trigger", "--attr-match=idVendor=0783"])
        print("udev rule installed. Replug the device if already connected.")

    print(f"\nDone. Activate with:\n  source {VENV}/bin/activate")
    print("\nThen run:\n  hantek connect\n  hantek roll --channels 1 2 --rate 440")
    return 0


if __name__ == "__main__":
    sys.exit(main())
