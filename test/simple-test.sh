#!/bin/bash
# simple-test.sh

echo "=== Simple Config Reloader Test ==="

# Create test file

TEST_FILE="/tmp/test-config-$$.yaml"
if [ -f $TEST_FILE ]; then
    rm -f $TEST_FILE
fi
echo "initial: config" > $TEST_FILE

echo "Test file: $TEST_FILE"
echo
echo "Starting config-reloader..."
echo "Try modifying $TEST_FILE in another terminal"
echo "Press Ctrl+C to stop"
echo

# Run with custom command
CHECK_INTERVAL=2 \
CONFIG_FILES="$TEST_FILE" \
CUSTOM_COMMAND="echo 'Reload would happen now: $(date)'" \
LOG_LEVEL=INFO \
python3 config-reloader.py

# Trap and cleanup on exit
trap "echo 'Stopping test...'; rm -f $TEST_FILE; exit" SIGINT SIGTERM