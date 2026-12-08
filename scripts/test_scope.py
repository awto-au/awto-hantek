#!/usr/bin/env python3
"""Scope component smoke tests — imports, file existence, syntax checks.

Usage:
  python scripts/test_scope.py
"""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LOG_DIR = REPO / "tmp" / "logs"
VENV_PYTHON = REPO / ".venv-ft" / "bin" / "python"


def run_check(label: str, cmd: list[str], log_file: Path) -> bool:
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO))
    ok = result.returncode == 0
    output = (result.stdout + result.stderr).strip()
    log_file.write_text(output + "\n")
    status = "✓" if ok else "✗"
    print(f"{status} {label}  → {log_file.name}")
    if not ok:
        print(f"  {output[:200]}")
    return ok


def main() -> int:
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # Clear stale logs
    for f in LOG_DIR.glob("*.log"):
        f.unlink(missing_ok=True)

    results = []

    # Import check
    results.append(run_check(
        "websockets + hantek1008 imports",
        [str(VENV_PYTHON), "-c",
         "import websockets; from hantek1008 import Hantek1008; print('OK')"],
        LOG_DIR / "scope_imports.log",
    ))

    # scope.html exists
    exists = (REPO / "scope.html").exists()
    log = LOG_DIR / "scope_html.log"
    log.write_text(f"{'✓' if exists else '✗'} scope.html {'exists' if exists else 'NOT FOUND'}\n")
    print(f"{'✓' if exists else '✗'} scope.html exists  → {log.name}")
    results.append(exists)

    # scope_server.py syntax
    results.append(run_check(
        "scope_server.py syntax",
        [str(VENV_PYTHON), "-m", "py_compile", str(REPO / "scope_server.py")],
        LOG_DIR / "scope_server_syntax.log",
    ))

    # USB device check (informational only)
    dev_result = subprocess.run(
        [str(VENV_PYTHON), "-c",
         "import usb.core; d=usb.core.find(idVendor=0x0783,idProduct=0x5725); print('detected' if d else 'not found')"],
        capture_output=True, text=True, cwd=str(REPO),
    )
    dev_status = dev_result.stdout.strip()
    log = LOG_DIR / "scope_device.log"
    log.write_text(dev_status + "\n")
    print(f"ℹ Hantek device: {dev_status}  → {log.name}")

    passed = sum(results)
    total = len(results)
    print(f"\n{passed}/{total} checks passed — logs in {LOG_DIR}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
