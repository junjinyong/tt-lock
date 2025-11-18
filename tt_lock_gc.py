#!/usr/bin/env python3
"""
TT-Lock Garbage Collector Daemon

Runs in the background to clean up stale lock files from processes that no longer exist.
Should be run as a system service or background daemon.
"""

import os
import sys
import time
import signal
from pathlib import Path
from datetime import datetime

# Constants
LOCK_DIR = Path("/tmp")
DEVICE_IDS = {0, 1, 2, 3}
CHECK_INTERVAL = 30  # Check every 30 seconds
LOCK_PATTERN = "tt_lock_*_*.lock"

# Global flag for graceful shutdown
running = True

def signal_handler(signum, frame):
    """Handle shutdown signals gracefully."""
    global running
    print(f"\nReceived signal {signum}. Shutting down garbage collector...")
    running = False

def is_process_alive(pid: int) -> bool:
    """Check if a process with given PID is still running."""
    try:
        # Send signal 0 to check if process exists (doesn't actually send signal)
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        # Process doesn't exist
        return False
    except PermissionError:
        # Process exists but we don't have permission (assume it's alive)
        return True
    except Exception:
        # Other errors, assume process might be alive
        return True

def parse_lock_file(lock_file: Path) -> tuple[int, int, int] | None:
    """
    Parse lock file to extract device_id and PID.
    Lock file format: tt_lock_[device]_[PID].lock
    
    Returns: (device_id, pid, None) or None if parsing fails
    """
    try:
        filename = lock_file.name
        # Format: tt_lock_[device]_[PID].lock
        parts = filename.replace("tt_lock_", "").replace(".lock", "").split("_")
        if len(parts) == 2:
            device_id = int(parts[0])
            pid = int(parts[1])
            return device_id, pid, None
    except Exception:
        pass
    return None

def read_lock_file_content(lock_file: Path) -> tuple[int, float, str] | None:
    """Read the content of a lock file to get PID, timestamp, and user."""
    try:
        with open(lock_file, 'r') as f:
            content = f.read().split(',')
            pid = int(content[0])
            timestamp = float(content[1])
            user = content[2].strip()
            return pid, timestamp, user
    except Exception:
        return None

def clean_stale_lock(lock_file: Path, reason: str) -> bool:
    """
    Remove a stale lock file.
    Returns True if successfully removed, False otherwise.
    """
    try:
        lock_file.unlink()
        return True
    except Exception as e:
        print(f"  ⚠️  Failed to remove {lock_file.name}: {e}")
        return False

def garbage_collect_once() -> dict:
    """
    Perform one garbage collection cycle.
    Returns statistics about the operation.
    """
    stats = {
        'total_locks': 0,
        'stale_locks': 0,
        'cleaned': 0,
        'failed': 0,
        'active_locks': 0
    }
    
    # Find all lock files
    lock_files = list(LOCK_DIR.glob(LOCK_PATTERN))
    stats['total_locks'] = len(lock_files)
    
    for lock_file in lock_files:
        # Parse lock file name
        parsed = parse_lock_file(lock_file)
        if not parsed:
            print(f"  ⚠️  Invalid lock file format: {lock_file.name}")
            stats['failed'] += 1
            continue
        
        device_id, pid, _ = parsed
        
        # Check if process is alive
        if not is_process_alive(pid):
            # Process is dead, clean up the lock
            print(f"  🧹 Cleaning stale lock: {lock_file.name} (PID {pid} not found)")
            stats['stale_locks'] += 1
            
            if clean_stale_lock(lock_file, "Process not found"):
                stats['cleaned'] += 1
            else:
                stats['failed'] += 1
        else:
            stats['active_locks'] += 1
    
    return stats

def run_daemon(foreground: bool = False):
    """
    Run the garbage collector daemon.
    
    Args:
        foreground: If True, run in foreground with logging. If False, run silently.
    """
    global running
    
    # Setup signal handlers
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    if foreground:
        print("🔒 TT-Lock Garbage Collector Started")
        print(f"   Monitoring: {LOCK_DIR}")
        print(f"   Check interval: {CHECK_INTERVAL} seconds")
        print(f"   Press Ctrl+C to stop\n")
    
    cycle_count = 0
    
    while running:
        cycle_count += 1
        
        if foreground:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            print(f"[{timestamp}] Cycle #{cycle_count}: Checking for stale locks...")
        
        stats = garbage_collect_once()
        
        if foreground:
            if stats['stale_locks'] > 0:
                print(f"  ✓ Cleaned {stats['cleaned']}/{stats['stale_locks']} stale locks")
                if stats['failed'] > 0:
                    print(f"  ⚠️  Failed to clean {stats['failed']} locks")
            else:
                print(f"  ✓ No stale locks found ({stats['active_locks']} active)")
            print()
        
        # Sleep until next check (with periodic wakeup to check running flag)
        for _ in range(CHECK_INTERVAL):
            if not running:
                break
            time.sleep(1)
    
    if foreground:
        print("\n🔒 TT-Lock Garbage Collector Stopped")

def main():
    """Main entry point for the garbage collector."""
    import argparse
    
    global CHECK_INTERVAL
    
    parser = argparse.ArgumentParser(
        description="TT-Lock Garbage Collector - Clean up stale lock files"
    )
    parser.add_argument(
        '--foreground', '-f',
        action='store_true',
        help='Run in foreground with logging (default: background/silent)'
    )
    parser.add_argument(
        '--interval', '-i',
        type=int,
        default=CHECK_INTERVAL,
        help=f'Check interval in seconds (default: {CHECK_INTERVAL})'
    )
    parser.add_argument(
        '--once',
        action='store_true',
        help='Run once and exit (don\'t start daemon)'
    )
    
    args = parser.parse_args()
    CHECK_INTERVAL = args.interval
    
    if args.once:
        # Run once and exit
        print("🔒 TT-Lock Garbage Collector - Single Run")
        stats = garbage_collect_once()
        print(f"\nResults:")
        print(f"  Total locks found: {stats['total_locks']}")
        print(f"  Active locks: {stats['active_locks']}")
        print(f"  Stale locks: {stats['stale_locks']}")
        print(f"  Cleaned: {stats['cleaned']}")
        if stats['failed'] > 0:
            print(f"  Failed: {stats['failed']}")
        sys.exit(0)
    
    # Run as daemon
    run_daemon(foreground=args.foreground)

if __name__ == "__main__":
    main()
