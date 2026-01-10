#!/usr/bin/env python3
"""
Kubernetes Config Reloader Sidecar

Monitors configuration files for changes and manages application lifecycle via
signals or custom commands. Supports shared process namespaces for advanced
signaling and command execution.
"""

import argparse
import hashlib
import logging
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional

# Configure logging
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("config-reloader")


class ConfigReloader:
    def __init__(self, args: argparse.Namespace):
        self.interval = args.interval
        self.config_files = [Path(p.strip()) for p in args.config_files.split(",") if p.strip()]
        self.signal_name = args.signal
        self.custom_command = args.custom_command
        self.pid_file = Path(args.pid_file) if args.pid_file else None
        self.target_pid_arg = args.process_id
        self.use_pid_1 = args.use_pid_1
        self.test_mode = args.test_mode
        self.file_hashes = {}

        if not self.config_files:
            raise ValueError("No configuration files specified")

        self._log_configuration()

    def _log_configuration(self):
        logger.info("Initializing Config Reloader")
        logger.info(f"  Interval: {self.interval}s")
        logger.info(f"  Watching: {', '.join(str(p) for p in self.config_files)}")
        logger.info(f"  Signal: {self.signal_name}")
        
        if self.custom_command:
            logger.info(f"  Command: {self.custom_command}")
        if self.pid_file:
            logger.info(f"  PID File: {self.pid_file}")
        
        if self.test_mode:
            logger.warning("Running in TEST MODE - no signals/commands will be executed")

    def _get_file_hash(self, path: Path) -> Optional[str]:
        """Compute MD5 hash of a file, verifying existence."""
        try:
            # resolve() handles symlinks
            real_path = path.resolve()
            if not real_path.exists():
                logger.warning(f"File not found: {path}")
                return None
                
            return hashlib.md5(real_path.read_bytes()).hexdigest()
        except Exception as e:
            logger.debug(f"Failed to hash {path}: {e}")
            return None

    def _check_for_changes(self) -> List[Path]:
        """Scan all config files for hash changes."""
        changed = []
        for path in self.config_files:
            new_hash = self._get_file_hash(path)
            if not new_hash:
                continue

            old_hash = self.file_hashes.get(path)
            
            # Initial load
            if old_hash is None:
                self.file_hashes[path] = new_hash
                logger.debug(f"Tracking file: {path}")
                continue

            if new_hash != old_hash:
                logger.info(f"Change detected in {path}")
                self.file_hashes[path] = new_hash
                changed.append(path)
        
        return changed

    def _get_target_pid(self) -> Optional[int]:
        """Resolve the target PID from file or arguments."""
        # 1. Try PID file
        if self.pid_file:
            try:
                if self.pid_file.exists():
                    return int(self.pid_file.read_text().strip())
                logger.warning(f"PID file missing: {self.pid_file}")
            except Exception as e:
                logger.error(f"Failed to read PID file: {e}")

        # 2. Try explicit PID argument
        if self.target_pid_arg:
            try:
                return int(self.target_pid_arg)
            except ValueError:
                logger.error(f"Invalid PROCESS_ID format: {self.target_pid_arg}")

        return None

    def _execute_command(self, cmd: str) -> bool:
        """Execute a shell command with timeout."""
        if self.test_mode:
            logger.info(f"[TEST] Executing: {cmd}")
            return True

        try:
            result = subprocess.run(
                cmd,
                shell=True,
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                logger.info("Command executed successfully")
                if result.stdout.strip():
                    logger.debug(f"Output: {result.stdout}")
                return True
            
            logger.error(f"Command failed (code {result.returncode}): {result.stderr}")
            return False
            
        except subprocess.TimeoutExpired:
            logger.error("Command execution timed out")
            return False
        except Exception as e:
            logger.error(f"Execution error: {e}")
            return False

    def _trigger_reload(self):
        """Execute the configured reload strategy."""
        target_pid = self._get_target_pid()

        # Strategy 1: Custom Command (possibly via nsenter)
        if self.custom_command:
            cmd = self.custom_command
            if target_pid:
                # Inject into target namespace
                cmd = f"nsenter -t {target_pid} -a -- {self.custom_command}"
                logger.info(f"Target PID {target_pid} found. Injecting command via nsenter.")
            else:
                logger.info("No target PID found. Executing command locally.")
            
            return self._execute_command(cmd)

        # Strategy 2: Signal
        pid_to_signal = target_pid if target_pid else (1 if self.use_pid_1 else None)
        
        if not pid_to_signal:
            logger.error("No valid PID found to signal")
            return False

        try:
            sig = getattr(signal, self.signal_name)
            if self.test_mode:
                logger.info(f"[TEST] Sending {self.signal_name} to PID {pid_to_signal}")
                return True
                
            os.kill(pid_to_signal, sig)
            logger.info(f"Sent {self.signal_name} to PID {pid_to_signal}")
            return True
            
        except AttributeError:
            logger.error(f"Invalid signal name: {self.signal_name}")
        except ProcessLookupError:
            logger.error(f"PID {pid_to_signal} not found")
        except PermissionError:
            logger.error(f"Permission denied signaling PID {pid_to_signal}")
        except Exception as e:
            logger.error(f"Signal validation failed: {e}")
            
        return False

    def run(self):
        """Start the monitoring loop."""
        logger.info("Starting monitor loop...")
        
        # Initial scan
        self._check_for_changes()

        # Graceful shutdown
        def shutdown(signum, frame):
            logger.info("Shutdown signal received")
            sys.exit(0)
            
        signal.signal(signal.SIGTERM, shutdown)
        signal.signal(signal.SIGINT, shutdown)

        while True:
            try:
                if self._check_for_changes():
                    self._trigger_reload()
                time.sleep(self.interval)
            except KeyboardInterrupt:
                break
            except Exception as e:
                logger.error(f"Unexpected error: {e}")
                time.sleep(self.interval)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Kubernetes Config Reloader Sidecar",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    # Define arguments mapping to env vars
    parser.add_argument(
        "--interval", "-i",
        type=int,
        default=int(os.getenv("CHECK_INTERVAL", "10")),
        help="Polling interval in seconds (env: CHECK_INTERVAL)"
    )
    parser.add_argument(
        "--config-files", "-c",
        default=os.getenv("CONFIG_FILES", ""),
        help="Comma-separated paths to monitor (env: CONFIG_FILES)"
    )
    parser.add_argument(
        "--pid-file", "-p",
        default=os.getenv("PID_FILE"),
        help="Path to application PID file (env: PID_FILE)"
    )
    parser.add_argument(
        "--signal", "-s",
        default=os.getenv("SIGNAL", "SIGHUP"),
        help="Signal to send (env: SIGNAL)"
    )
    parser.add_argument(
        "--custom-command",
        default=os.getenv("CUSTOM_COMMAND"),
        help="Command to run on change (env: CUSTOM_COMMAND)"
    )
    parser.add_argument(
        "--process-id",
        default=os.getenv("PROCESS_ID"),
        help="Fixed target PID (env: PROCESS_ID)"
    )
    parser.add_argument(
        "--no-pid-1",
        action="store_false",
        dest="use_pid_1",
        default=os.getenv("USE_PID_1", "true").lower() == "true",
        help="Disable fallback to signaling PID 1"
    )
    parser.add_argument(
        "--test-mode",
        action="store_true",
        default=os.getenv("TEST_MODE", "false").lower() == "true",
        help="Dry run mode"
    )

    return parser.parse_args()


if __name__ == "__main__":
    try:
        args = parse_args()
        if not args.config_files:
            print("Error: --config-files or CONFIG_FILES is required", file=sys.stderr)
            sys.exit(1)
            
        ConfigReloader(args).run()
    except Exception as e:
        logger.fatal(f"Startup failure: {e}")
        sys.exit(1)