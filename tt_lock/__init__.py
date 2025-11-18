import os
import sys
import time
import fcntl
import signal
import atexit
import getpass
from pathlib import Path

# --- Configuration ---
LOCK_DIR = Path("/tmp")
DEVICE_IDS = {0, 1, 2, 3}
LOCK_WAIT_SECONDS = 5
RESET_COMMAND = "tt-smi -r"

def get_lock_file_path(device_id: int, pid: int = os.getpid()) -> Path:
    """Generates the path for the lock file."""
    return LOCK_DIR / f"tt_lock_{device_id}_{pid}.lock"

def check_tt_visible_devices() -> set[int]:
    """Validates and parses the TT_VISIBLE_DEVICES environment variable."""
    devices_str = os.getenv("TT_VISIBLE_DEVICES")
    if not devices_str:
        raise RuntimeError("TT_VISIBLE_DEVICES environment variable is NOT set.")

    try:
        requested_devices = {int(d.strip()) for d in devices_str.split(',') if d.strip()}
    except ValueError:
        raise RuntimeError(f"TT_VISIBLE_DEVICES value '{devices_str}' must contain comma-separated integers.")

    if not requested_devices.issubset(DEVICE_IDS):
        invalid_devices = requested_devices - DEVICE_IDS
        raise RuntimeError(f"Invalid device IDs in TT_VISIBLE_DEVICES: {invalid_devices}. Must be among {DEVICE_IDS}.")
        
    return requested_devices

def acquire_lock(device_id: int) -> tuple[Path, object]:
    """Attempts to acquire a file lock for a device. Returns (lock_path, file_handle)."""
    lock_file = get_lock_file_path(device_id)
    
    # Wait loop to check if any lock file for this device exists
    while True:
        existing_locks = list(LOCK_DIR.glob(f"tt_lock_{device_id}_*.lock"))
        if not existing_locks:
            break
        print(f"Waiting for lock on device {device_id}...")
        time.sleep(LOCK_WAIT_SECONDS)

    # Lock not found, attempt to create and acquire an exclusive lock
    try:
        f = open(lock_file, 'w')
        # Write initial content (e.g., PID, timestamp, user)
        username = getpass.getuser()
        f.write(f"{os.getpid()},{time.time()},{username}")
        f.flush()
        # Acquire exclusive lock (non-blocking)
        fcntl.lockf(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Return both path and file handle (must keep file open to maintain lock)
        return lock_file, f
    except BlockingIOError:
        # Handle race condition: another process acquired the lock
        f.close()
        if lock_file.exists():
            lock_file.unlink()
        # Retry from the beginning
        return acquire_lock(device_id) 
    except Exception as e:
        # Clean up partial file if error occurred
        try:
            f.close()
        except:
            pass
        if lock_file.exists():
            try:
                lock_file.unlink()
            except:
                pass
        raise RuntimeError(f"Failed to acquire lock for device {device_id}: {e}")

def release_locks(acquired_locks: list[tuple[Path, object]]):
    """Closes file handles and removes all acquired lock files."""
    for lock_file, file_handle in acquired_locks:
        try:
            # Close the file handle (releases the lock)
            if file_handle:
                file_handle.close()
            # Remove the lock file
            if lock_file.exists():
                lock_file.unlink()
            print(f"Released lock: {lock_file.name}")
        except Exception as e:
            print(f"Warning: Could not remove lock file {lock_file.name}: {e}")

def perform_reset(devices: set[int], acquired_locks: list = None):
    """Performs the device reset command."""
    import subprocess
    print(f"--- Performing device reset using: {RESET_COMMAND} ---")
    try:
        result = subprocess.run(RESET_COMMAND.split(), capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            print("--- Reset complete. ---")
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
        # Release locks after reset if provided
        if acquired_locks:
            release_locks(acquired_locks)


def main():
    """Main execution entry point for `python -m tt_lock`."""
    
    # 1. Check/Validate TT_VISIBLE_DEVICES
    try:
        devices_to_lock = check_tt_visible_devices()
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    acquired_locks = []
    
    # Register cleanup handler to run on exit (even with exceptions)
    def cleanup_handler():
        if acquired_locks:
            release_locks(acquired_locks)
    
    atexit.register(cleanup_handler)
    
    # Setup signal handlers for clean shutdown
    def signal_handler(signum, frame):
        print(f"\nReceived signal {signum}. Cleaning up locks...")
        sys.exit(1)  # atexit will call cleanup_handler
    
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    try:
        # 2. Check for TT_RESET=1 and perform conditional reset
        if os.getenv("TT_RESET") == "1":
            print("TT_RESET=1 detected. Acquiring locks on all devices (0-3) for reset...")
            
            # Acquire locks on ALL devices for reset
            reset_locks = []
            try:
                for device_id in sorted(DEVICE_IDS):
                    lock_info = acquire_lock(device_id)
                    reset_locks.append(lock_info)
                    print(f"Acquired lock on device {device_id} for reset.")
                
                # Perform reset with all devices locked
                perform_reset(DEVICE_IDS, reset_locks)
            except Exception as e:
                # Clean up any acquired reset locks on error
                release_locks(reset_locks)
                raise e


        # 3. Acquire Locks for Requested Devices
        print(f"Attempting to acquire locks for devices: {devices_to_lock}")
        for device_id in sorted(devices_to_lock):
            lock_info = acquire_lock(device_id)
            acquired_locks.append(lock_info)
            print(f"Successfully acquired lock on device {device_id}.")

        # 4. Run the User Program (The rest of the script/command after -m tt_lock)
        print("\n--- Device locks acquired. Running user program... ---")
        
        program_args = sys.argv[1:]
        if program_args:
            import subprocess
            print(f"Executing: {' '.join(program_args)}")
            
            # Run subprocess and wait for completion
            # atexit will handle lock cleanup on exit
            result = subprocess.run(program_args)
            sys.exit(result.returncode)
        else:
            print("No program arguments provided. Locks acquired and released.")
        
        print("--- Program finished. ---")


    except Exception as e:
        print(f"\nFATAL ERROR: {e}", file=sys.stderr)
        sys.exit(1)
        # atexit will handle lock cleanup

if __name__ == "__main__":
    main()
