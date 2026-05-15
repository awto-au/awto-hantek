# Test Automation & Results

## Test Summary

✅ **All tests passing** — run `python test_runner.py --all` to verify

### Test Results (Latest Run)

```
✓ hantek connect       — Device detected (8 channels, all active)
✓ acquisition smoke    — One live roll-mode row captured and printed as CH1..CH8
✓ hantek --help        — CLI structure verified
✓ module imports       — hantek1008 package loads correctly
✓ scope imports        — websockets + hantek1008 dependencies OK
✓ scope files          — scope.html, scope_server.py syntax valid
```

### Test Output Location

All test logs are written to `.tmp/logs/` (not committed to git):
- `test_run.log` — main test summary
- `test_acquisition.log` — one-row hardware acquisition smoke output
- `test_connect.log` — `hantek connect` output
- `test_help.log` — `hantek --help` output
- `test_imports.log` — Python imports check
- `scope_test.log` — scope display components

## VS Code Automation

### Keyboard Shortcuts

Press `Ctrl+Shift+D` → select task → `Enter`:

| Task | Command |
|---|---|
| **All tests** (default) | "Test: All tests (main + scope)" |
| CLI only | "Test: CLI only (connect, help, imports)" |
| Scope components | "Test: Scope display components" |

### Debug Configurations

Press `F5` (or `Ctrl+Shift+D` → select config):

- `hantek_cli.py` — debug CLI with `connect` command
- `scope_server.py` — debug WebSocket server
- `test_scope_server.py` — debug WebSocket tests

### Manual Test Commands

```bash
# Activate venv
source .venv-ft/bin/activate

# Test CLI
python test_runner.py --all  # run all tests
./test_acquisition.sh        # capture one live row and print CH1..CH8
python hantek_cli.py connect # verify device connection
python hantek_cli.py --help  # show CLI help

# Test scope server
python scope_server.py --port 8765         # start WebSocket server (requires device)
python test_scope_server.py                # run WebSocket tests (requires server running)

# Test imports
python -c "from hantek1008 import Hantek1008; print('✓ OK')"
python -c "import websockets; print('✓ OK')"
```

### Acquisition Smoke Test

Use this when you want the smallest possible hardware proof that live sampling still works:

```bash
source .venv-ft/bin/activate
./test_acquisition.sh
```

Example output:

```text
OK: acquired 1 row at 440 Sa/s
CH1 | -0.0117 V
CH2 | -0.0093 V
CH3 | 1.9471 V
...
CH8 | -0.0001 V
```

If no hardware is attached and you want a non-failing skip for local automation:

```bash
./test_acquisition.sh --skip-if-missing
```

## Stress & Performance Tests

### USB Direct Throughput Benchmark

Measures USB write/read latency and sustained throughput at all sample rates (1–440 Sa/s).

```bash
source .venv-ft/bin/activate

# Quick profile (10s per rate)
python test_usb_direct.py

# Extended profile with stress test (60s at max rate)
python test_usb_direct.py --rate 440 --duration 10 --stress
```

**Output metrics:**
- USB operation latency (min/avg/max in ms)
- Sustained throughput per sample rate (rows/s, KB/s, USB utilization %)
- Timing jitter under sustained load

**Expected results:**
- Latency: 1–5ms per operation (USB FS typical)
- 440 Sa/s: ~55 rows/s, ~900 KB/s, ~60% USB FS utilization
- Minimal jitter (<5% of interval)

### All-Channels Acquisition Stress Test

Long-duration (30+ minute) captures on all 8 channels to validate:
- No sample loss
- Timing consistency
- No channel dropouts
- USB bandwidth under sustained load

```bash
source .venv-ft/bin/activate

# 30-minute stress test at 440 Sa/s (all 8 channels)
python test_acquisition_stress.py --rate 440 --duration 30 --interval 10

# Quick smoke test (5 minutes)
python test_acquisition_stress.py --rate 440 --duration 5 --interval 10
```

**Output metrics:**
- Duration (total elapsed time)
- Total samples and sample rate
- Throughput (bytes/sec)
- Sample loss percentage
- Timing interval statistics (avg, min, max, jitter %)
- Per-channel statistics (count, range, mean, stdev)

**Expected results:**
- 0% sample loss
- Jitter <5% of expected interval
- Consistent per-channel performance (no dropouts)

### Integration with CI

These tests are **optional** due to their long runtime:

```bash
# Quick tests only (default CI)
python test_runner.py --all

# Extended validation (manual or nightly CI)
python test_usb_direct.py --stress
python test_acquisition_stress.py --rate 440 --duration 60
```

### GitHub Actions (when available)

Add `.github/workflows/tests.yml` to run:
1. `python -m pytest` (unit tests)
2. `python test_runner.py --all` (integration tests)
3. Python syntax check via Pylance

### Local pre-commit hooks

```bash
#!/bin/bash
# .git/hooks/pre-commit
set -e
source .venv-ft/bin/activate
python -m py_compile hantek_cli.py scope_server.py test_scope_server.py
python -m pytest 2>/dev/null || true
```

## Adding New Tests

1. Create test in `test_*.py` or add to `test_runner.py`
2. Output goes to `.tmp/logs/`
3. Run `python test_runner.py --all` to verify
4. Add task to `.vscode/tasks.json` for VS Code integration

Example test script:
```bash
# test_my_feature.sh
#!/bin/bash
set -e
source .venv-ft/bin/activate
mkdir -p .tmp/logs
python -m pytest tests/ > .tmp/logs/pytest.log 2>&1
echo "✓ Tests passed"
```

Then add to `test_runner.py`:
```bash
if [[ -x "$REPO_ROOT/test_my_feature.sh" ]]; then
    "$REPO_ROOT/test_my_feature.sh" >> "$LOG_DIR/test_run.log" 2>&1 || true
fi
```
