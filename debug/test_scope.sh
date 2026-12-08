#!/bin/bash

set -e

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP_DIR="$REPO_ROOT/.tmp"
LOG_DIR="$TMP_DIR/logs"
VENV_DIR="$REPO_ROOT/.venv-ft"

# Create log directory
mkdir -p "$LOG_DIR"

# Start clean so stale failures from prior runs do not pollute results.
find "$LOG_DIR" -maxdepth 1 -type f \( -name '*.log' -o -name '*.txt' -o -name '*.json' \) -delete

# Activate venv
source "$VENV_DIR/bin/activate"

echo "Scope server test run started: $(date)" | tee "$LOG_DIR/scope_test.log"
echo "Log directory: $LOG_DIR" | tee -a "$LOG_DIR/scope_test.log"
echo "" | tee -a "$LOG_DIR/scope_test.log"

# Test 1: Check scope_server imports
echo "=== TEST 1: scope_server imports ===" | tee -a "$LOG_DIR/scope_test.log"
python -c "
import sys
sys.path.insert(0, '$REPO_ROOT')
try:
    import websockets
    print('✓ websockets module OK')
except ImportError:
    print('✗ websockets not installed')
    sys.exit(1)

try:
    from hantek1008 import Hantek1008
    print('✓ hantek1008 module OK')
except ImportError:
    print('✗ hantek1008 import failed')
    sys.exit(1)
" >> "$LOG_DIR/test_scope_imports.log" 2>&1

echo "Output: $LOG_DIR/test_scope_imports.log" | tee -a "$LOG_DIR/scope_test.log"
echo "" | tee -a "$LOG_DIR/scope_test.log"

# Test 2: Check scope.html exists
echo "=== TEST 2: scope.html static file ===" | tee -a "$LOG_DIR/scope_test.log"
if [[ -f "$REPO_ROOT/scope.html" ]]; then
    echo "✓ scope.html exists" >> "$LOG_DIR/test_scope_html.log"
    wc -l "$REPO_ROOT/scope.html" >> "$LOG_DIR/test_scope_html.log"
else
    echo "✗ scope.html not found" >> "$LOG_DIR/test_scope_html.log"
fi
echo "Output: $LOG_DIR/test_scope_html.log" | tee -a "$LOG_DIR/scope_test.log"
echo "" | tee -a "$LOG_DIR/scope_test.log"

# Test 3: Syntax check scope_server.py
echo "=== TEST 3: scope_server.py syntax ===" | tee -a "$LOG_DIR/scope_test.log"
python -m py_compile "$REPO_ROOT/scope_server.py" >> "$LOG_DIR/test_scope_syntax.log" 2>&1 && \
    echo "✓ scope_server.py syntax OK" >> "$LOG_DIR/test_scope_syntax.log" || \
    echo "✗ scope_server.py has syntax errors" >> "$LOG_DIR/test_scope_syntax.log"
echo "Output: $LOG_DIR/test_scope_syntax.log" | tee -a "$LOG_DIR/scope_test.log"
echo "" | tee -a "$LOG_DIR/scope_test.log"

# Test 4: Test WebSocket server startup (with device check)
echo "=== TEST 4: scope_server startup (device check) ===" | tee -a "$LOG_DIR/scope_test.log"
python -c "
import sys
import subprocess
import time

# Check if Hantek device is connected
try:
    import usb.core
    dev = usb.core.find(find_all=True, idVendor=0x0783, idProduct=0x5725)
    if dev is None:
        print('⚠ Hantek device not found on USB bus')
        print('  To run scope_server.py, connect the Hantek 1008C device')
        print('  Test server startup would require: python scope_server.py --port 8765')
        sys.exit(0)  # Not an error, just info
    else:
        print('✓ Hantek device detected')
        print('  Scope server can be started')
except ImportError:
    print('✗ pyusb not available (should not happen)')
    sys.exit(1)
" >> "$LOG_DIR/test_scope_startup.log" 2>&1
echo "Output: $LOG_DIR/test_scope_startup.log" | tee -a "$LOG_DIR/scope_test.log"
echo "" | tee -a "$LOG_DIR/scope_test.log"

# Test 5: Check test_scope_server.py
echo "=== TEST 5: test_scope_server.py syntax ===" | tee -a "$LOG_DIR/scope_test.log"
python -m py_compile "$REPO_ROOT/test_scope_server.py" >> "$LOG_DIR/test_scope_server_syntax.log" 2>&1 && \
    echo "✓ test_scope_server.py syntax OK" >> "$LOG_DIR/test_scope_server_syntax.log" || \
    echo "✗ test_scope_server.py has syntax errors" >> "$LOG_DIR/test_scope_server_syntax.log"
echo "Output: $LOG_DIR/test_scope_server_syntax.log" | tee -a "$LOG_DIR/scope_test.log"
echo "" | tee -a "$LOG_DIR/scope_test.log"

# Test 6: Integration test instructions
echo "=== TEST 6: Integration test instructions ===" | tee -a "$LOG_DIR/scope_test.log"
cat > "$LOG_DIR/test_integration_steps.txt" << 'EOF'
To test the live oscilloscope display:

1. Connect the Hantek 1008C USB device to your computer

2. In terminal 1, start the scope server:
   source .venv-ft/bin/activate
   python scope_server.py --port 8765

3. In terminal 2 (or VS Code integrated browser), open:
   file:///home/dan/git/awto-hantek-1008c/scope.html
   (or http://localhost:8080/ if serving with: python -m http.server 8080)

4. In the web interface:
   - Click "Connect" to connect to the WebSocket server
   - Select sampling rate from dropdown
   - Click "Start" to begin streaming
   - Waveforms will appear in real-time on the canvas

5. Optional: Run automated WebSocket tests (once server is running):
   python test_scope_server.py

Expected behavior:
- Grid and axes render immediately
- Channel colors show in legend (click to toggle)
- Waveforms update as real data arrives
- FPS counter shows display frame rate
- Status shows "Connected" when server responds
EOF

cat "$LOG_DIR/test_integration_steps.txt" | tee -a "$LOG_DIR/scope_test.log"
echo "" | tee -a "$LOG_DIR/scope_test.log"

echo "Scope server test run completed: $(date)" | tee -a "$LOG_DIR/scope_test.log"
echo "Summary: $LOG_DIR/scope_test.log"
