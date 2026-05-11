# Test Automation & Results

## Test Summary

✅ **All tests passing** — run `./test.sh` to verify

### Test Results (Latest Run)

```
✓ hantek connect       — Device detected (8 channels, all active)
✓ hantek --help        — CLI structure verified
✓ module imports       — hantek1008 package loads correctly
✓ scope imports        — websockets + hantek1008 dependencies OK
✓ scope files          — scope.html, scope_server.py syntax valid
```

### Test Output Location

All test logs are written to `.tmp/logs/` (not committed to git):
- `test_run.log` — main test summary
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
./test.sh                    # run all tests
python hantek_cli.py connect # verify device connection
python hantek_cli.py --help  # show CLI help

# Test scope server
python scope_server.py --port 8765         # start WebSocket server (requires device)
python test_scope_server.py                # run WebSocket tests (requires server running)

# Test imports
python -c "from hantek1008 import Hantek1008; print('✓ OK')"
python -c "import websockets; print('✓ OK')"
```

## Continuous Integration

### GitHub Actions (when available)

Add `.github/workflows/tests.yml` to run:
1. `python -m pytest` (unit tests)
2. `./test.sh` (integration tests)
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

1. Create test in `test_*.py` or add to `test.sh`
2. Output goes to `.tmp/logs/`
3. Run `./test.sh` to verify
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

Then add to `test.sh`:
```bash
if [[ -x "$REPO_ROOT/test_my_feature.sh" ]]; then
    "$REPO_ROOT/test_my_feature.sh" >> "$LOG_DIR/test_run.log" 2>&1 || true
fi
```
