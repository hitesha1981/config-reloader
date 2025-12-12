# Config Reloader Sidecar
# Author: Hitesh Agrawal

A lightweight Kubernetes sidecar container that watches configuration files and triggers application reloads when changes are detected.

## Features

- ✅ Watches multiple config files for changes
- ✅ Follows symlinks (monitors actual file content)
- ✅ Sends signals to PID 1 (main container process)
- ✅ Supports custom reload commands
- ✅ Environment variable configuration
- ✅ Zero dependencies (pure Python stdlib)
- ✅ Kubernetes optimized

## Quick Start

### Build Docker Image
```bash
docker build -t config-reloader:latest .
```
### To test locally
# Create test config file
```bash
echo "test_config=1" > /tmp/test.conf
```
# Run reloader
```bash
CHECK_INTERVAL=10 CONFIG_FILES="/tmp/test.conf" python config-reloader.py
```

### Configuration
All configuration is via environment variables:

| Variable        | Default     | Description                                 |
|-----------------|-------------|---------------------------------------------|
| `CHECK_INTERVAL` | `10`        | Polling interval in seconds                 |
| `CONFIG_FILES`   | *(required)* | Comma-separated file paths                  |
| `SIGNAL`         | `SIGHUP`    | Signal to send to PID 1                     |
| `CUSTOM_COMMAND` | `-`         | Custom command to run instead of a signal   |
| `USE_PID_1`      | `true`      | Send to PID 1 (`false` for custom command only) |
| `LOG_LEVEL`      | `INFO`      | One of: `DEBUG`, `INFO`, `WARNING`, `ERROR` |


# How It Works
File Watching: Hashes config files at regular intervals

Change Detection: Compares hashes to detect changes

Reload Trigger:

If CUSTOM_COMMAND: Executes the shell command

Else: Sends specified signal to PID 1

PID 1 Assumption: Main container runs as PID 1 (standard in Kubernetes)

# Requirements
# Kubernetes Pod Spec
```bash
spec:
  shareProcessNamespace: true  # Required for PID access
  containers:
  - name: reloader
    securityContext:
      runAsUser: 0            # Run as root
      capabilities:
        add: ["KILL"]         # Signal sending capability
```
## Sample Run

![Sample Run Preview](img/config-reloader.jpg)
