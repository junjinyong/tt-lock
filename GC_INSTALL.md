# TT-Lock Garbage Collector Installation Guide

## Overview

The garbage collector automatically cleans up stale lock files from processes that have died or been killed with SIGKILL.

## Installation Methods

### Method 1: Systemd Service (Recommended for Production)

**Step 1: Install the package**
```bash
cd /path/to/tt-lock
pip install -e .
```

**Step 2: Copy the systemd service file**
```bash
sudo cp tt-lock-gc.service /etc/systemd/system/
```

**Step 3: Reload systemd and enable the service**
```bash
sudo systemctl daemon-reload
sudo systemctl enable tt-lock-gc
sudo systemctl start tt-lock-gc
```

**Step 4: Verify it's running**
```bash
sudo systemctl status tt-lock-gc
```

**Step 5: View logs (optional)**
```bash
# View recent logs
sudo journalctl -u tt-lock-gc -n 50

# Follow logs in real-time
sudo journalctl -u tt-lock-gc -f
```

### Method 2: Manual/Cron Job

**One-time cleanup:**
```bash
tt-lock-gc --once
```

**Add to crontab (run every minute):**
```bash
# Edit crontab
crontab -e

# Add this line:
* * * * * /usr/bin/python3 /usr/local/bin/tt-lock-gc.py --once >> /var/log/tt-lock-gc.log 2>&1
```

### Method 3: Foreground for Testing

**Run in foreground with logging:**
```bash
tt-lock-gc --foreground
```

**With custom interval:**
```bash
tt-lock-gc --foreground --interval 60  # Check every 60 seconds
```

## Service Management

### Start/Stop/Restart
```bash
sudo systemctl start tt-lock-gc
sudo systemctl stop tt-lock-gc
sudo systemctl restart tt-lock-gc
```

### Enable/Disable Auto-start
```bash
sudo systemctl enable tt-lock-gc   # Start on boot
sudo systemctl disable tt-lock-gc  # Don't start on boot
```

### Check Status
```bash
sudo systemctl status tt-lock-gc
```

### View Logs
```bash
# Last 50 lines
sudo journalctl -u tt-lock-gc -n 50

# Follow logs
sudo journalctl -u tt-lock-gc -f

# Logs from today
sudo journalctl -u tt-lock-gc --since today
```

## Configuration

### Change Check Interval

Edit `/etc/systemd/system/tt-lock-gc.service`:
```ini
[Service]
ExecStart=/usr/bin/python3 /usr/local/bin/tt_lock_gc.py --interval 60
```

Then reload and restart:
```bash
sudo systemctl daemon-reload
sudo systemctl restart tt-lock-gc
```

### Security Settings

The service runs as root (required to clean locks from all users) but with restricted permissions:
- `NoNewPrivileges=true` - Can't escalate privileges
- `ProtectSystem=strict` - Read-only system directories
- `ProtectHome=true` - No access to user home directories
- `ReadWritePaths=/tmp` - Only /tmp is writable

## Troubleshooting

### Service Won't Start

Check the status and logs:
```bash
sudo systemctl status tt-lock-gc
sudo journalctl -u tt-lock-gc -n 50
```

Common issues:
- Python path incorrect in service file
- Script not installed in `/usr/local/bin/`
- Permissions issue

### Manual Test

Test the garbage collector manually:
```bash
# Create a fake stale lock
echo "99999,$(date +%s),test" > /tmp/tt_lock_0_99999.lock

# Run GC once
tt-lock-gc --once

# Verify it was cleaned
ls /tmp/tt_lock_*.lock
```

### View Active Locks

```bash
tt-lock show
```

## Uninstallation

```bash
# Stop and disable service
sudo systemctl stop tt-lock-gc
sudo systemctl disable tt-lock-gc

# Remove service file
sudo rm /etc/systemd/system/tt-lock-gc.service

# Reload systemd
sudo systemctl daemon-reload

# Uninstall package
pip uninstall tt-lock
```
