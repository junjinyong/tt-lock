#!/usr/bin/env python3
"""
Setup script for tt-lock library.
Installs both the Python module and the command-line tool.
"""

from setuptools import setup, find_packages

setup(
    name="tt-lock",
    version="1.0.0",
    description="Device lock system for TT hardware",
    author="TT Lock Team",
    packages=["tt_lock"],
    py_modules=["tt_lock_cli", "tt_lock_gc"],
    python_requires=">=3.8",
    entry_points={
        "console_scripts": [
            "tt-lock=tt_lock_cli:main_cli",
            "tt-lock-gc=tt_lock_gc:main",
        ],
    },
    scripts=["tt_lock_cli.py", "tt_lock_gc.py"],
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
    ],
)
