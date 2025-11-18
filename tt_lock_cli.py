#!/usr/bin/env python3
"""
Standalone CLI entry point script for tt-lock commands.
"""
import sys
import time
import os
import subprocess
from pathlib import Path
from datetime import datetime, timedelta

# Constants (duplicated from __init__.py to make this standalone)
LOCK_DIR = Path("/tmp")
DEVICE_IDS = {0, 1, 2, 3}
LOCK_WAIT_SECONDS = 5
RESET_COMMAND = "tt-smi -r"

def get_lock_info(lock_file: Path):
    """Reads PID, timestamp, and user from a lock file."""
    try:
        with open(lock_file, 'r') as f:
            content = f.read().split(',')
            pid = int(content[0])
            timestamp = float(content[1])
            user = content[2].strip()
            return pid, timestamp, user
    except Exception:
        return None

def tt_lock_show():
    """Displays lock holder and duration for each device."""
    print("## 🔒 Device Lock Status")
    print("-" * 50)
    print(f"{'Device':<8}{'PID':<8}{'User':<12}{'Held For':<12}")
    print("-" * 50)

    current_time = time.time()
    found_locks = False

    for device_id in sorted(DEVICE_IDS):
        lock_files = list(LOCK_DIR.glob(f"tt_lock_{device_id}_*.lock"))
        
        if lock_files:
            lock_file = lock_files[0]
            info = get_lock_info(lock_file)
            found_locks = True
            
            if info:
                pid, start_time, user = info
                duration = timedelta(seconds=int(current_time - start_time))
                print(f"{device_id:<8}{pid:<8}{user:<12}{str(duration):<12}")
            else:
                print(f"{device_id:<8}{'ERROR':<8}{'N/A':<12}{'N/A':<12}")
        else:
            print(f"{device_id:<8}{'FREE':<8}{'-':<12}{'-':<12}")
            
    if not found_locks:
        print("\n✅ All devices are currently FREE.")
    else:
        print(f"\n🔒 {len([d for d in DEVICE_IDS if list(LOCK_DIR.glob(f'tt_lock_{d}_*.lock'))])} device(s) locked")
        
    print("-" * 50)

def tt_lock_reset():
    """Acquires locks on all devices (0-3), then runs tt-smi -r."""
    print("## 🔄 Device Reset Utility")
    print("Acquiring locks on devices 0, 1, 2, 3 for reset...")

    acquired_locks = []
    try:
        # Acquire locks on all devices
        for device_id in sorted(DEVICE_IDS):
            # Wait loop to check if any lock file for this device exists
            while True:
                existing_locks = list(LOCK_DIR.glob(f"tt_lock_{device_id}_*.lock"))
                if not existing_locks:
                    break
                print(f"Waiting for lock on device {device_id}...")
                time.sleep(LOCK_WAIT_SECONDS)
            
            # Acquire lock
            try:
                import fcntl
                lock_file = LOCK_DIR / f"tt_lock_{device_id}_{os.getpid()}.lock"
                f = open(lock_file, 'w')
                import getpass
                username = getpass.getuser()
                f.write(f"{os.getpid()},{time.time()},{username}")
                f.flush()
                fcntl.lockf(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired_locks.append((lock_file, f))
                print(f"✓ Acquired lock on device {device_id}")
            except Exception as e:
                print(f"Failed to acquire lock on device {device_id}: {e}")
                raise
        
        print("\n✓ All devices locked. Executing reset command...")
        print(f"Executing: {RESET_COMMAND}")
        try:
            result = subprocess.run(RESET_COMMAND.split(), capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                print("✓ Device reset successful.")
            else:
                print(f"Warning: Reset command exited with code {result.returncode}")
                if result.stderr:
                    print(f"Error output: {result.stderr}")
        except subprocess.TimeoutExpired:
            print("Warning: Reset command timed out")
        except FileNotFoundError:
            print(f"Warning: Command '{RESET_COMMAND}' not found. Skipping reset.")
        except Exception as e:
            print(f"Warning: Reset command failed: {e}")
    
    finally:
        # Always release locks
        print("\nReleasing locks...")
        for lock_file, file_handle in acquired_locks:
            try:
                if file_handle:
                    file_handle.close()
                if lock_file.exists():
                    lock_file.unlink()
                print(f"Released lock: {lock_file.name}")
            except Exception as e:
                print(f"Warning: Could not remove lock file {lock_file.name}: {e}")

def main_cli():
    """Entry point for the tt-lock command-line tool."""
    if len(sys.argv) < 2:
        print("Usage: tt-lock <show|reset>")
        sys.exit(1)

    command = sys.argv[1].lower()

    if command == "show":
        tt_lock_show()
    elif command == "reset":
        tt_lock_reset()
    else:
        print(f"Unknown command: {command}. Use 'show' or 'reset'.")
        sys.exit(1)

if __name__ == "__main__":
    main_cli()
