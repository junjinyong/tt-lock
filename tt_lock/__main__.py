"""
Entry point for `python -m tt_lock` command.
This module wraps a Python program with device locking.
"""

# Import from the __init__.py in the same directory
from . import main

if __name__ == "__main__":
    main()
