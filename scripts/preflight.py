#!/usr/bin/env python3
"""Preflight check: detect and optionally stop a running scope_server.py.

Usage:
  python scripts/preflight.py [--stop] [--quiet]

Exit codes:
  0 — no scope server running (clear to use USB)
  1 — scope server running (and --stop was not given, or stop failed)
"""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def find_scope_server_pids() -> list[int]:
    result = subprocess.run(
        ["pgrep", "-f", "scope_server.py"],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        return []
    return [int(p) for p in result.stdout.split() if p.strip().isdigit()]


def is_scope_server_running() -> bool:
    return bool(find_scope_server_pids())


def stop_scope_server() -> bool:
    """Kill all scope_server.py processes. Returns True if none remain."""
    pids = find_scope_server_pids()
    if not pids:
        return True
    subprocess.run(["kill"] + [str(p) for p in pids], capture_output=True)
    return not bool(find_scope_server_pids())


def main() -> int:
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--stop", action="store_true", help="Kill scope_server.py if running")
    p.add_argument("--quiet", action="store_true", help="Suppress output")
    args = p.parse_args()

    pids = find_scope_server_pids()
    if not pids:
        if not args.quiet:
            print("preflight: scope_server_running=false  usb_exclusive=clear")
        return 0

    if not args.quiet:
        print(f"preflight: scope_server_running=true  pids={pids}  usb_exclusive=blocked")

    if args.stop:
        ok = stop_scope_server()
        if not args.quiet:
            print(f"preflight: action=stop  result={'ok' if ok else 'failed'}")
        return 0 if ok else 1

    if not args.quiet:
        print("preflight: action=abort  hint: run with --stop or kill scope_server.py manually")
    return 1


if __name__ == "__main__":
    sys.exit(main())
