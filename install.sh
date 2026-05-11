#!/usr/bin/env bash
# install.sh — set up the awto-hantek-1008c environment with uv.
#
# Requirements:
#   uv      — https://docs.astral.sh/uv/  (curl -LsSf https://astral.sh/uv/install.sh | sh)
#   python3.14t — sudo dnf install python3.14-freethreading   (Fedora)
#                 sudo apt install python3.14-nogil            (Debian/Ubuntu PPA)
#
# Usage:
#   ./install.sh            # core deps only
#   ./install.sh --dev      # core + dev deps (matplotlib, numpy, PyQt6 …)
#   ./install.sh --udev     # also install the udev rule for USB access

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$REPO_DIR/.venv-ft"
UDEV_RULE_SRC="$REPO_DIR/reference/Hantek1008C/60-hantek-1008C.rules"
UDEV_RULE_DST="/etc/udev/rules.d/60-hantek-1008C.rules"

DEV=0
UDEV=0
for arg in "$@"; do
    case "$arg" in
        --dev)  DEV=1 ;;
        --udev) UDEV=1 ;;
        -h|--help)
            echo "Usage: $0 [--dev] [--udev]"
            echo "  --dev   also install optional dev deps (matplotlib, numpy, PyQt6)"
            echo "  --udev  install udev rule so non-root users can access the device"
            exit 0
            ;;
        *)
            echo "Unknown option: $arg" >&2; exit 1 ;;
    esac
done

# --- check uv ---
if ! command -v uv &>/dev/null; then
    echo "ERROR: uv not found." >&2
    echo "  Install:  curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
    exit 1
fi
echo "uv: $(uv --version)"

# --- check python3.14t ---
if ! command -v python3.14t &>/dev/null; then
    echo "WARNING: python3.14t (free-threaded) not found — falling back to python3." >&2
    echo "  Fedora:  sudo dnf install python3.14-freethreading" >&2
    echo "  Ubuntu:  sudo apt install python3.14-nogil" >&2
    PYTHON_BIN="python3"
else
    PYTHON_BIN="python3.14t"
    echo "python: $($PYTHON_BIN --version)"
fi

# --- create venv ---
echo ""
echo "Creating virtual environment at $VENV_DIR …"
uv venv --python "$PYTHON_BIN" --clear "$VENV_DIR"

# --- install core deps ---
echo ""
echo "Installing core dependencies …"
uv pip install --python "$VENV_DIR/bin/python" -e "$REPO_DIR"

# --- install dev deps ---
if [[ $DEV -eq 1 ]]; then
    echo ""
    echo "Installing dev dependencies …"
    # C-extension packages: use dnf (pre-built, fast, no headers required)
    sudo dnf install -y python3-matplotlib python3-numpy python3-pyqt6 python3-pyqtgraph
    # Pure-Python extras: use uv pip
    uv pip install --python "$VENV_DIR/bin/python" six python-dateutil
fi

# --- udev rule ---
if [[ $UDEV -eq 1 ]]; then
    echo ""
    if [[ ! -f "$UDEV_RULE_SRC" ]]; then
        echo "ERROR: udev rule not found at $UDEV_RULE_SRC" >&2
        exit 1
    fi
    echo "Installing udev rule → $UDEV_RULE_DST (requires sudo) …"
    sudo cp "$UDEV_RULE_SRC" "$UDEV_RULE_DST"
    sudo udevadm control --reload-rules
    sudo udevadm trigger --attr-match=idVendor=0783
    echo "udev rule installed. Replug the device if it was already connected."
fi

# --- done ---
echo ""
echo "Done. Activate with:"
echo "  source $VENV_DIR/bin/activate"
echo ""
echo "Then run:"
echo "  hantek connect"
echo "  hantek roll --channels 1 2 --rate 440"
echo "  hantek burst --ns-per-div 500000"
echo "  hantek csv -o data.csv"
echo "  hantek live"
