# Config Reloader Sidecar
Author: Hitesh Agrawal

![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Kubernetes](https://img.shields.io/badge/kubernetes-sidecar-green)

A lightweight Kubernetes sidecar container that watches configuration files and triggers application reloads when changes are detected.

## Features

- ✅ **Universal Reloading**: Works with any application (Nginx, NATS, etc.)
- ✅ **Shared Namespace Support**: Can signal strict process isolation environments
- ✅ **Custom Commands**: Run arbitrary commands (e.g., `nginx -s reload`) inside the main container
- ✅ **PID File Monitoring**: Precise signaling using PID files
- ✅ **Lightweight**: Zero dependencies (pure Python), Alpine-based
- ✅ **Kubernetes Native**: Designed for sidecar patterns

## Quick Start

### Build Docker Image
```bash
docker build -t config-reloader:latest .
```

### Configuration
All configuration is via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `CHECK_INTERVAL` | `10` | Polling interval in seconds |
| `CONFIG_FILES` | *(required)* | Comma-separated file paths to watch |
| `PID_FILE` | `-` | Path to application PID file (e.g., `/var/run/nginx.pid`) |
| `CUSTOM_COMMAND` | `-` | Custom command to run. Uses `nsenter` if `PID_FILE` is set. |
| `SIGNAL` | `SIGHUP` | Signal to send if no `CUSTOM_COMMAND` is set |
| `PROCESS_ID` | `-` | Fixed target PID (fallback if no `PID_FILE`) |
| `USE_PID_1` | `true` | Send to PID 1 (fallback) |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |


# How It Works

1.  **File Watching**: The reloader computes MD5 hashes of specified config files every `CHECK_INTERVAL`.
2.  **Change Detection**: If a hash changes, a reload is triggered.
3.  **Reload Execution**:
    *   **Mode A (Signal)**: Reads the target PID from `PID_FILE` and sends the configured `SIGNAL` (e.g., `SIGHUP`).
    *   **Mode B (Custom Command)**: Reads the target PID from `PID_FILE` and uses `nsenter` to execute `CUSTOM_COMMAND` inside the target process's namespaces (mount, network, pid, etc.).

## Architecture
![Config Reloader Architecture](img/architecture.png)

## Requirements

To support signaling and `nsenter`, the Pod must be configured with **Shared Process Namespace**.

### Kubernetes Pod Spec Example

```yaml
spec:
  shareProcessNamespace: true  # Required!
  volumes:
  - name: run-dir
    emptyDir: {}               # Shared volume for PID file
  containers:
  - name: my-app
    volumeMounts:
    - name: run-dir
      mountPath: /var/run
    # App must write its PID to this file
    
  - name: config-reloader
    image: config-reloader:latest
    env:
    - name: PID_FILE
      value: "/var/run/my-app.pid"
    volumeMounts:
    - name: run-dir
      mountPath: /var/run
    securityContext:
      runAsUser: 0
      capabilities:
        add: ["SYS_PTRACE", "SYS_ADMIN", "KILL"] # Required for nsenter
```
