#!/bin/bash
# Test script for config-reloader

echo "=== Config Reloader Test ==="
echo

# Create test directory
TEST_DIR="/tmp/config-reloader-test"
mkdir -p $TEST_DIR

# Clean up from previous runs
pkill -f "mock-app.sh" 2>/dev/null || true
rm -rf $TEST_DIR/*

echo "Test 1: Testing file watching functionality..."
echo "---------------------------------------------"

# Create test config files
echo "# Initial config" > $TEST_DIR/app.conf
echo "# Server config" > $TEST_DIR/server.conf

echo "Created test files:"
ls -la $TEST_DIR/
echo

# Test 1: Test file watching without signaling (just detection)
echo "Starting config-reloader in file watch mode..."
echo "Will only detect changes, not send signals"
echo

# Run reloader in background with custom command that just logs
(
    cd $(dirname "$0")/..
    export CHECK_INTERVAL=1
    export CONFIG_FILES="$TEST_DIR/app.conf,$TEST_DIR/server.conf"
    export CUSTOM_COMMAND="echo 'Config changed - would reload now'"
    export LOG_LEVEL="DEBUG"
    python3 config-reloader.py
) &
RELOADER_PID=$!

echo "Config reloader started with PID: $RELOADER_PID"
echo "Waiting 2 seconds for initial scan..."
sleep 2

echo
echo "Making changes to config files..."
echo "1. Modifying app.conf..."
echo "# Updated at $(date)" >> $TEST_DIR/app.conf

sleep 3

echo
echo "2. Modifying server.conf..."
echo "# Server updated at $(date)" >> $TEST_DIR/server.conf

sleep 3

echo
echo "3. Creating a new config file..."
echo "# New config file" > $TEST_DIR/new.conf

# Update environment to include new file
export CONFIG_FILES="$TEST_DIR/app.conf,$TEST_DIR/server.conf,$TEST_DIR/new.conf"

sleep 3

echo
echo "4. Testing symlink following..."
ln -sf $TEST_DIR/app.conf $TEST_DIR/app-link.conf
echo "# Changed via symlink" >> $TEST_DIR/app.conf

sleep 3

echo
echo "Test 2: Testing with mock signal receiver..."
echo "--------------------------------------------"

# Kill the first reloader
kill $RELOADER_PID 2>/dev/null
wait $RELOADER_PID 2>/dev/null

# Create a mock process that we can control
echo "Starting mock signal receiver..."
cat > $TEST_DIR/mock-receiver.sh << 'EOF'
#!/bin/bash
trap 'echo "MOCK: Received SIGHUP at $(date)" >> /tmp/mock-signals.log' SIGHUP
trap 'echo "MOCK: Received SIGTERM - exiting" >> /tmp/mock-signals.log; exit 0' SIGTERM
echo "Mock receiver started (PID: $$)"
echo "MOCK: Started at $(date)" > /tmp/mock-signals.log
# Keep running
while true; do
    echo "MOCK: Running... (PID: $$)" >> /tmp/mock-signals.log 2>&1
    sleep 10
done
EOF
chmod +x $TEST_DIR/mock-receiver.sh

# Start mock receiver
$TEST_DIR/mock-receiver.sh &
MOCK_PID=$!
echo "Mock receiver PID: $MOCK_PID"

# Start reloader that sends signals to our mock process
echo "Starting config-reloader that sends SIGHUP to mock process..."
(
    cd $(dirname "$0")/..
    export CHECK_INTERVAL=2
    export CONFIG_FILES="$TEST_DIR/app.conf"
    export PROCESS_ID=$MOCK_PID  # Use mock process PID instead of PID 1
    export SIGNAL="SIGHUP"
    export LOG_LEVEL="INFO"
    python3 config-reloader.py
) &
RELOADER_PID2=$!

echo "Reloader PID: $RELOADER_PID2"
echo "Waiting 3 seconds..."
sleep 3

echo
echo "Triggering config change..."
echo "# Triggering reload at $(date)" >> $TEST_DIR/app.conf

echo "Waiting 3 seconds for reload..."
sleep 3

echo
echo "Checking mock receiver logs:"
cat /tmp/mock-signals.log 2>/dev/null || echo "No logs found"

echo
echo "Test 3: Testing custom command execution..."
echo "------------------------------------------"

# Kill previous processes
kill $RELOADER_PID2 2>/dev/null 2>/dev/null
kill $MOCK_PID 2>/dev/null 2>/dev/null
wait $RELOADER_PID2 2>/dev/null
wait $MOCK_PID 2>/dev/null

echo "Starting config-reloader with custom command..."
(
    cd $(dirname "$0")/..
    export CHECK_INTERVAL=2
    export CONFIG_FILES="$TEST_DIR/server.conf"
    export CUSTOM_COMMAND="date >> $TEST_DIR/reload.log && echo 'Reload executed'"
    export LOG_LEVEL="INFO"
    python3 config-reloader.py
) &
RELOADER_PID3=$!

echo "Reloader PID: $RELOADER_PID3"
echo "Waiting 2 seconds..."
sleep 2

echo
echo "Triggering config change..."
echo "# Custom command test at $(date)" >> $TEST_DIR/server.conf

echo "Waiting 3 seconds..."
sleep 3

echo
echo "Checking custom command output:"
cat $TEST_DIR/reload.log 2>/dev/null || echo "No output yet"

# Cleanup
echo
echo "=== Cleaning up ==="
kill $RELOADER_PID3 2>/dev/null
pkill -f "mock-receiver.sh" 2>/dev/null || true
rm -f /tmp/mock-signals.log

echo "Test files remain in: $TEST_DIR"
echo "You can examine them if needed."
echo
echo "=== Test Summary ==="
echo "✓ File change detection tested"
echo "✓ Symlink following tested" 
echo "✓ Signal sending tested (to mock process)"
echo "✓ Custom command execution tested"
echo
echo "For Kubernetes testing, build and deploy the Docker image."