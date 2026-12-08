#!/usr/bin/env python3

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="test_runner",
        description="Switch-based test runner for fast, scope, acquisition, and CLI checks.",
    )
    parser.add_argument("--all", action="store_true", help="Run fast + scope + acquisition + cli tests")
    parser.add_argument("--fast", action="store_true", help="Run fast unittest suite only")
    parser.add_argument("--scope", action="store_true", help="Run scope test script only")
    parser.add_argument("--acq", action="store_true", help="Run acquisition smoke script only")
    parser.add_argument("--cli", action="store_true", help="Run CLI smoke checks only")
    parser.add_argument("--fast-only", action="store_true", help="Alias for --fast")
    return parser.parse_args()


def run_cmd(cmd: list[str], cwd: Path) -> None:
    subprocess.run(cmd, cwd=str(cwd), check=True)


def resolve_script(repo_root: Path, debug_name: str, legacy_name: str) -> Path | None:
    debug_path = repo_root / "debug" / debug_name
    if debug_path.is_file() and os.access(debug_path, os.X_OK):
        return debug_path

    legacy_path = repo_root / legacy_name
    if legacy_path.is_file() and os.access(legacy_path, os.X_OK):
        return legacy_path

    return None


def ensure_repo_venv(repo_root: Path) -> None:
    venv_root = repo_root / ".venv-ft"
    venv_python = venv_root / "bin" / "python"

    if not venv_python.exists():
        return

    current_virtual_env = os.environ.get("VIRTUAL_ENV")
    if current_virtual_env:
        try:
            if Path(current_virtual_env).resolve() == venv_root.resolve():
                return
        except OSError:
            pass

    try:
        if Path(sys.executable).resolve() == venv_python.resolve():
            return
    except OSError:
        pass

    os.execv(str(venv_python), [str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]])


def run_fast(repo_root: Path) -> None:
    print("=== FAST TESTS ===")
    run_cmd(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(repo_root / "tests"),
            "-p",
            "test_*_fast.py",
        ],
        cwd=repo_root,
    )


def run_scope(repo_root: Path) -> None:
    print("=== SCOPE TESTS ===")
    script = resolve_script(repo_root, "test_scope.sh", "test_scope.sh")
    if script is None:
        print("SKIP: debug/test_scope.sh not executable")
        return
    run_cmd([str(script)], cwd=repo_root)


def run_acq(repo_root: Path) -> None:
    print("=== ACQUISITION SMOKE ===")
    script = resolve_script(repo_root, "test_acquisition.sh", "test_acquisition.sh")
    if script is None:
        print("SKIP: debug/test_acquisition.sh not executable")
        return
    run_cmd([str(script)], cwd=repo_root)


def run_cli(repo_root: Path) -> None:
    print("=== CLI TEST: connect ===")
    run_cmd([sys.executable, str(repo_root / "hantek_cli.py"), "connect"], cwd=repo_root)
    print()

    print("=== CLI TEST: --help ===")
    run_cmd([sys.executable, str(repo_root / "hantek_cli.py"), "--help"], cwd=repo_root)
    print()

    print("=== CLI TEST: imports ===")
    run_cmd(
        [
            sys.executable,
            "-c",
            "from hantek1008 import Hantek1008, Hantek1008Raw; print('Imports OK')",
        ],
        cwd=repo_root,
    )


def main() -> int:
    repo_root = Path(__file__).resolve().parent
    ensure_repo_venv(repo_root)

    args = parse_args()

    run_fast_flag = args.fast or args.fast_only
    run_scope_flag = args.scope
    run_acq_flag = args.acq
    run_cli_flag = args.cli

    if args.all or not any([run_fast_flag, run_scope_flag, run_acq_flag, run_cli_flag]):
        run_fast_flag = True
        run_scope_flag = True
        run_acq_flag = True
        run_cli_flag = True

    print("Test run started")
    if run_fast_flag:
        run_fast(repo_root)
    if run_scope_flag:
        run_scope(repo_root)
    if run_acq_flag:
        run_acq(repo_root)
    if run_cli_flag:
        run_cli(repo_root)
    print("Test run completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
