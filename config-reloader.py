#!/usr/bin/env python3
"""
Kubernetes Config Reloader Sidecar
A lightweight sidecar that watches config files and reloads applications.
Assumes main container runs as PID 1 (standard in Kubernetes).
"""

import os
import sys
import time
import signal
import hashlib
import logging
import subprocess
import argparse
from typing import List

# Setup logging
logging.basicConfig(
    level=os.getenv('LOG_LEVEL', 'INFO').upper(),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class ConfigReloader:
    def __init__(self):
        # Get configuration from environment variables with defaults
        self.check_interval = int(os.getenv('CHECK_INTERVAL', '10'))
        self.config_files = self._parse_config_files()
        self.signal_name = os.getenv('SIGNAL', 'SIGHUP')
        self.custom_command = os.getenv('CUSTOM_COMMAND')
        self.process_id = os.getenv('PROCESS_ID')
        self.use_pid_1 = os.getenv('USE_PID_1', 'true').lower() == 'true'
        self.test_mode = os.getenv('TEST_MODE', 'false').lower() == 'true'
        self.file_hashes = {}
        
        # Validate
        if not self.config_files:
            raise ValueError("CONFIG_FILES environment variable is required")
        
        logger.info(f"Config Reloader initialized:")
        logger.info(f"  Check interval: {self.check_interval}s")
        logger.info(f"  Config files: {self.config_files}")
        logger.info(f"  Signal: {self.signal_name}")
        logger.info(f"  Use PID 1: {self.use_pid_1}")
        if self.custom_command:
            logger.info(f"  Custom command: {self.custom_command}")
        if self.process_id:
            logger.info(f"  Target PID: {self.process_id}")
        if self.test_mode:
            logger.info(f"  Test mode: enabled")
    
    def _parse_config_files(self) -> List[str]:
        """Parse config files from environment variable."""
        files_str = os.getenv('CONFIG_FILES', '')
        return [f.strip() for f in files_str.split(',') if f.strip()]
    
    def _get_file_hash(self, filepath: str) -> str:
        """Get hash of a file, following symlinks."""
        try:
            # Follow symlinks
            real_path = os.path.realpath(filepath)
            with open(real_path, 'rb') as f:
                return hashlib.md5(f.read()).hexdigest()
        except Exception as e:
            logger.debug(f"Could not read {filepath}: {e}")
            return ""
    
    def _check_for_changes(self) -> List[str]:
        """Check if any config files have changed."""
        changed = []
        for filepath in self.config_files:
            if not os.path.exists(filepath):
                logger.warning(f"Config file not found: {filepath}")
                continue
            
            old_hash = self.file_hashes.get(filepath)
            new_hash = self._get_file_hash(filepath)
            
            # Skip if file couldn't be read
            if not new_hash:
                continue
            
            # Initialize hash for new files
            if old_hash is None:
                self.file_hashes[filepath] = new_hash
                logger.debug(f"Started watching: {filepath}")
                continue
            
            if new_hash != old_hash:
                changed.append(filepath)
                self.file_hashes[filepath] = new_hash
                logger.info(f"Detected change: {filepath}")
        
        return changed
    
    def _send_signal_to_pid(self, pid: int) -> bool:
        """Send signal to a specific PID."""
        try:
            # Convert signal name to signal number
            sig = getattr(signal, self.signal_name)
            
            # Check if process exists
            try:
                os.kill(pid, 0)  # Check if process exists
            except ProcessLookupError:
                logger.error(f"Process {pid} does not exist")
                return False
            
            # Send signal
            os.kill(pid, sig)
            logger.info(f"Sent {self.signal_name} to PID {pid}")
            return True
            
        except AttributeError:
            logger.error(f"Invalid signal: {self.signal_name}")
            return False
        except PermissionError:
            logger.error(f"Permission denied sending signal to PID {pid}")
            logger.error("  - Are you running as root?")
            logger.error("  - In Kubernetes, ensure runAsUser: 0")
            logger.error("  - Locally, try: sudo ... or target your own PID")
            return False
        except Exception as e:
            logger.error(f"Error sending signal to PID {pid}: {e}")
            return False
    
    def _send_signal_to_pid_1(self) -> bool:
        """Send signal to PID 1 (main container process)."""
        if self.test_mode:
            logger.info(f"[TEST] Would send {self.signal_name} to PID 1")
            return True
        return self._send_signal_to_pid(1)
    
    def _execute_custom_command(self) -> bool:
        """Execute custom reload command."""
        try:
            logger.info(f"Executing: {self.custom_command}")
            
            if self.test_mode:
                logger.info(f"[TEST] Would execute: {self.custom_command}")
                return True
            
            result = subprocess.run(
                self.custom_command,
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
            else:
                logger.error(f"Command failed with code {result.returncode}")
                if result.stderr:
                    logger.error(f"Error: {result.stderr}")
                return False
                
        except subprocess.TimeoutExpired:
            logger.error("Command timed out")
            return False
        except Exception as e:
            logger.error(f"Error executing command: {e}")
            return False
    
    def _trigger_reload(self):
        """Trigger application reload."""
        # Priority: custom_command > process_id > pid_1
        if self.custom_command:
            return self._execute_custom_command()
        elif self.process_id:
            try:
                pid = int(self.process_id)
                return self._send_signal_to_pid(pid)
            except ValueError:
                logger.error(f"Invalid PROCESS_ID: {self.process_id}")
                return False
        elif self.use_pid_1:
            return self._send_signal_to_pid_1()
        else:
            logger.error("No reload method configured")
            return False
    
    def run(self):
        """Main monitoring loop."""
        logger.info("Starting config reloader...")
        
        # Initial hash calculation
        for filepath in self.config_files:
            if os.path.exists(filepath):
                self.file_hashes[filepath] = self._get_file_hash(filepath)
        
        # Setup graceful shutdown
        def shutdown(signum, frame):
            logger.info("Shutting down...")
            sys.exit(0)
        
        signal.signal(signal.SIGTERM, shutdown)
        signal.signal(signal.SIGINT, shutdown)
        
        logger.info(f"Monitoring {len(self.config_files)} config file(s)")
        
        # Main loop
        while True:
            try:
                changed = self._check_for_changes()
                if changed:
                    logger.info(f"Files changed: {', '.join(changed)}")
                    if not self._trigger_reload():
                        if not self.test_mode:
                            logger.warning("Reload failed")
                
                time.sleep(self.check_interval)
                
            except KeyboardInterrupt:
                logger.info("Interrupted by user")
                break
            except Exception as e:
                logger.error(f"Monitoring error: {e}")
                time.sleep(self.check_interval)


def main():
    """Entry point."""
    # Set logging level from environment
    log_level = os.getenv('LOG_LEVEL', 'INFO').upper()
    logging.getLogger().setLevel(log_level)
    
    try:
        reloader = ConfigReloader()
        reloader.run()
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()