"""
CLI entry point for running the Hurricane Climatology Viewer.
"""

import argparse
import sys
from climatology.viewer.server import run_server

def main():
    parser = argparse.ArgumentParser(description="Hurricane Climatology Map Viewer")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Port to listen on (default: 8080)")
    parser.add_argument("--open", action="store_true", help="Automatically open browser on startup")
    args = parser.parse_args()

    run_server(host=args.host, port=args.port, open_browser=args.open)

if __name__ == "__main__":
    main()
