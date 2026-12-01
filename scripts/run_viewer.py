#!/usr/bin/env python3
"""
Convenience launcher for the Hurricane Climatology Map Viewer.
Usage:
    python scripts/run_viewer.py [--port 8080] [--open]
"""

import os
import sys

# Ensure repository root is on sys.path
repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

from climatology.viewer.__main__ import main

if __name__ == "__main__":
    main()
