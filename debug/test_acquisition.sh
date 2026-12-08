#!/bin/bash

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP_DIR="$REPO_ROOT/.tmp"
LOG_DIR="$TMP_DIR/logs"
VENV_DIR="$REPO_ROOT/.venv-ft"
LOG_FILE="$LOG_DIR/test_acquisition.log"
SAMPLE_RATE=440
SKIP_IF_MISSING=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --rate)
            SAMPLE_RATE="$2"
            shift 2
            ;;
        --skip-if-missing)
            SKIP_IF_MISSING=1
            shift
            ;;
        -h|--help)
            cat <<'EOF'
Usage: ./test_acquisition.sh [--rate 440] [--skip-if-missing]

Reads one roll-mode sample row from the Hantek and prints one line per channel.
EOF
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            exit 1
            ;;
    esac
done

mkdir -p "$LOG_DIR"
source "$VENV_DIR/bin/activate"
export HANTEK_TEST_SAMPLE_RATE="$SAMPLE_RATE"
export HANTEK_TEST_SKIP_IF_MISSING="$SKIP_IF_MISSING"

if pgrep -f 'python scope_server.py --port 8765' >/dev/null 2>&1; then
    echo "FAILED: scope_server.py is running and holding the USB device." | tee "$LOG_FILE"
    echo "Stop the scope server before running acquisition smoke tests." | tee -a "$LOG_FILE"
    exit 1
fi

set +e
python - <<'PY' > "$LOG_FILE" 2>&1
import os

import usb.core
from usb.core import USBError

from hantek1008 import Hantek1008

sample_rate = int(os.environ["HANTEK_TEST_SAMPLE_RATE"])
skip_if_missing = os.environ["HANTEK_TEST_SKIP_IF_MISSING"] == "1"

probe = usb.core.find(idVendor=0x0783, idProduct=0x5725)
if probe is None:
    print("SKIP: Hantek 1008C not detected on USB bus.")
    raise SystemExit(0 if skip_if_missing else 2)

device = Hantek1008()
try:
    device.connect()
    device.init()
    row = next(device.request_samples_roll_mode_single_row(sampling_rate=sample_rate, mode="volt"))
    print(f"OK: acquired 1 row at {sample_rate} Sa/s")
    for ch in range(8):
        print(f"CH{ch + 1} | {float(row.get(ch, 0.0)):.4f} V")
except USBError as exc:
    print(f"FAILED: USB error during acquisition: {exc}")
    raise SystemExit(1)
except Exception as exc:
    print(f"FAILED: acquisition error: {exc}")
    raise SystemExit(1)
finally:
    try:
        device.close()
    except Exception:
        pass
PY
status=$?
set -e
cat "$LOG_FILE"

if [[ $status -eq 2 && $SKIP_IF_MISSING -eq 1 ]]; then
    exit 0
fi

exit $status