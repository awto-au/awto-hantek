# Tests

## Fast tests (no hardware required)

```bash
source .venv-ft/bin/activate
python test_runner.py --all
# or
python -m pytest tests/ -q
```

All 40 tests pass. Output goes to `tmp/logs/`.

Test modules in `tests/`:
- `test_scope_html_fast.py` — scope.html structure and JS function presence
- `test_scope_server_fast.py` — `_SimulatedScopeDevice`, self-test, stream protocol
- `test_hantek_cli_fast.py` — CLI argument parsing and subcommand structure
- `test_scope_cli_fast.py` — scope_cli WebSocket client protocol
- `test_channel_diags_fast.py` — channel_diags argument and output format

## Hardware tests (device required)

```bash
# One roll-mode row — smallest hardware proof
python scripts/test_acquisition.py
python scripts/test_acquisition.py --skip-if-missing   # exits 0 when no device

# Scope component checks (imports, syntax, USB detect)
python scripts/test_scope.py

# WebSocket tests (scope_server.py must be running: python scope_server.py --port 8766)
python scripts/test_scope_server.py
```

## Benchmarks (device required)

```bash
# USB latency and sustained throughput at all sample rates
python scripts/test_usb_direct.py --rate 440 --duration 30

# Long-duration acquisition stress test (all 8 channels)
python scripts/test_acquisition_stress.py --rate 440 --duration 30 --interval 10
```

Expected results:
- Latency: 1–5 ms/operation (USB FS)
- 440 Sa/s: ~55 rows/s, ~900 KB/s, ~60% USB FS utilisation
- Sample loss: <0.1%
- Jitter: <5% of interval
