#!/bin/bash

set -e

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
TMP_DIR="$REPO_ROOT/.tmp"
LOG_DIR="$TMP_DIR/logs"
VENV_DIR="$REPO_ROOT/.venv-ft"
FAST_ONLY=0

if [[ "${1:-}" == "--fast-only" ]]; then
    FAST_ONLY=1
fi

# Create log directory
mkdir -p "$LOG_DIR"

# Start clean so stale failures from prior runs do not pollute results.
find "$LOG_DIR" -maxdepth 1 -type f \( -name '*.log' -o -name '*.txt' -o -name '*.json' \) -delete

# Activate venv
source "$VENV_DIR/bin/activate"

echo "Test run started: $(date)" | tee "$LOG_DIR/test_run.log"
echo "Log directory: $LOG_DIR" | tee -a "$LOG_DIR/test_run.log"
echo "" | tee -a "$LOG_DIR/test_run.log"

# Fast unit tests (no hardware, designed to run in a few seconds)
echo "=== FAST TESTS: python -m unittest discover ===" | tee -a "$LOG_DIR/test_run.log"
python -m unittest discover -s "$REPO_ROOT/tests" -p "test_*_fast.py" \
    >> "$LOG_DIR/test_fast_unittest.log" 2>&1 || {
    echo "FAILED: fast unit tests" | tee -a "$LOG_DIR/test_run.log"
    cat "$LOG_DIR/test_fast_unittest.log" | tee -a "$LOG_DIR/test_run.log"
    exit 1
}
echo "Output: $LOG_DIR/test_fast_unittest.log" | tee -a "$LOG_DIR/test_run.log"
echo "" | tee -a "$LOG_DIR/test_run.log"

if [[ "$FAST_ONLY" -eq 1 ]]; then
    echo "Fast-only mode complete." | tee -a "$LOG_DIR/test_run.log"
    echo "Summary: $LOG_DIR/test_run.log"
    exit 0
fi

# Run scope tests separately (if they exist)
if [[ -x "$REPO_ROOT/test_scope.sh" ]]; then
    echo "Running scope display tests..." | tee -a "$LOG_DIR/test_run.log"
    "$REPO_ROOT/test_scope.sh" >> "$LOG_DIR/test_run.log" 2>&1 || true
    echo "" | tee -a "$LOG_DIR/test_run.log"
fi

# Run direct hardware acquisition smoke test (if it exists)
if [[ -x "$REPO_ROOT/test_acquisition.sh" ]]; then
    echo "=== HARDWARE TEST: acquisition smoke ===" | tee -a "$LOG_DIR/test_run.log"
    "$REPO_ROOT/test_acquisition.sh" >> "$LOG_DIR/test_run.log" 2>&1 || {
        echo "FAILED: acquisition smoke" | tee -a "$LOG_DIR/test_run.log"
    }
    echo "Output: $LOG_DIR/test_acquisition.log" | tee -a "$LOG_DIR/test_run.log"
    echo "" | tee -a "$LOG_DIR/test_run.log"
fi

# Test 1: hantek connect
echo "=== TEST 1: hantek connect ===" | tee -a "$LOG_DIR/test_run.log"
python hantek_cli.py connect >> "$LOG_DIR/test_connect.log" 2>&1 || {
    echo "FAILED: hantek connect" | tee -a "$LOG_DIR/test_run.log"
    cat "$LOG_DIR/test_connect.log" | tee -a "$LOG_DIR/test_run.log"
}
echo "Output: $LOG_DIR/test_connect.log" | tee -a "$LOG_DIR/test_run.log"
echo "" | tee -a "$LOG_DIR/test_run.log"

# Test 2: hantek --help
echo "=== TEST 2: hantek --help ===" | tee -a "$LOG_DIR/test_run.log"
python hantek_cli.py --help >> "$LOG_DIR/test_help.log" 2>&1
echo "Output: $LOG_DIR/test_help.log" | tee -a "$LOG_DIR/test_run.log"
echo "" | tee -a "$LOG_DIR/test_run.log"

# Test 3: check imports
echo "=== TEST 3: check imports ===" | tee -a "$LOG_DIR/test_run.log"
python -c "from hantek1008 import Hantek1008, Hantek1008Raw; print('✓ Imports OK')" >> "$LOG_DIR/test_imports.log" 2>&1
echo "Output: $LOG_DIR/test_imports.log" | tee -a "$LOG_DIR/test_run.log"
echo "" | tee -a "$LOG_DIR/test_run.log"

echo "Test run completed: $(date)" | tee -a "$LOG_DIR/test_run.log"
echo "Summary: $LOG_DIR/test_run.log"
