"""
Lightweight Local HTTP Server for Hurricane Climatology Viewer
Serves the viewer application and provides JSON API endpoints for
the layer catalog, 2D raster grids, and cell lookups.
"""

import argparse
import http.server
import json
import mimetypes
import os
import socket
import sys
import urllib.parse
from typing import Any, Dict, Optional

from .adapter import ClimatologyAdapter, get_default_adapter

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


class ClimatologyRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Custom request handler for local REST API and static frontend assets."""

    def __init__(self, *args, adapter: Optional[ClimatologyAdapter] = None, **kwargs):
        self.adapter = adapter or get_default_adapter()
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def do_OPTIONS(self):
        """Handle CORS preflight requests."""
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self):
        """Route GET requests to API handlers or static file serving."""
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        # API Endpoints
        if path == "/api/health":
            self._handle_health()
        elif path == "/api/catalog":
            self._handle_catalog()
        elif path == "/api/layer":
            self._handle_layer(query)
        elif path == "/api/cell":
            self._handle_cell(query)
        elif path in ("/", "/index.html"):
            self._serve_file(os.path.join(STATIC_DIR, "index.html"), "text/html; charset=utf-8")
        elif path.startswith("/static/"):
            rel_path = path[len("/static/"):]
            file_path = os.path.join(STATIC_DIR, rel_path)
            self._serve_static(file_path)
        else:
            # Fallback to static directory
            rel_path = path.lstrip("/")
            file_path = os.path.join(STATIC_DIR, rel_path)
            if os.path.isfile(file_path):
                self._serve_static(file_path)
            else:
                self._send_json_error(404, f"Path not found: {path}")

    def _handle_health(self):
        self._send_json_response(200, {
            "status": "ok",
            "version": self.adapter.version,
            "dataset": self.adapter.clim.manifest.get("dataset_name"),
        })

    def _handle_catalog(self):
        try:
            catalog = self.adapter.get_catalog()
            self._send_json_response(200, catalog)
        except Exception as e:
            self._send_json_error(500, f"Error building catalog: {e}")

    def _handle_layer(self, query: Dict[str, list]):
        basin = query.get("basin", ["atlantic"])[0]
        window = query.get("window", ["since_1966"])[0]
        metric = query.get("metric", ["storm_count"])[0]
        secondary = query.get("secondary", [None])[0]

        try:
            layer = self.adapter.get_layer(basin, window, metric, secondary)
            self._send_json_response(200, layer)
        except ValueError as e:
            self._send_json_error(400, str(e))
        except Exception as e:
            self._send_json_error(500, f"Server error extracting layer: {e}")

    def _handle_cell(self, query: Dict[str, list]):
        if "lat" not in query or "lon" not in query:
            self._send_json_error(400, "Missing required query parameters: 'lat' and 'lon'.")
            return

        try:
            lat = float(query["lat"][0])
            lon = float(query["lon"][0])
        except ValueError:
            self._send_json_error(400, "Invalid 'lat' or 'lon' parameter: must be floating point numbers.")
            return

        basin = query.get("basin", ["atlantic"])[0]
        window = query.get("window", ["since_1966"])[0]

        try:
            cell_data = self.adapter.get_cell(lat, lon, basin, window)
            self._send_json_response(200, cell_data)
        except ValueError as e:
            self._send_json_error(400, str(e))
        except Exception as e:
            self._send_json_error(500, f"Server error querying cell: {e}")

    def _serve_file(self, full_path: str, content_type: str):
        if not os.path.isfile(full_path):
            self._send_json_error(404, f"File not found: {os.path.basename(full_path)}")
            return
        try:
            with open(full_path, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self._send_cors_headers()
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            self._send_json_error(500, f"Error reading file: {e}")

    def _serve_static(self, full_path: str):
        # Resolve real path to prevent directory traversal
        real_static = os.path.realpath(STATIC_DIR)
        real_target = os.path.realpath(full_path)
        if not real_target.startswith(real_static) or not os.path.isfile(real_target):
            self._send_json_error(404, "Static file not found.")
            return

        mime_type, _ = mimetypes.guess_type(real_target)
        if not mime_type:
            if real_target.endswith(".json") or real_target.endswith(".geojson"):
                mime_type = "application/json"
            elif real_target.endswith(".woff2"):
                mime_type = "font/woff2"
            elif real_target.endswith(".woff"):
                mime_type = "font/woff"
            else:
                mime_type = "application/octet-stream"

        self._serve_file(real_target, mime_type)

    def _send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json_response(self, status_code: int, data: Any):
        body = json.dumps(data, separators=(",", ":")).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_cors_headers()
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _send_json_error(self, status_code: int, message: str):
        self._send_json_response(status_code, {"error": message, "status": status_code})

    def log_message(self, format: str, *args):
        # Suppress noisy GET logs in tests/benchmark; uncomment if verbose needed
        pass


def find_available_port(host: str, start_port: int = 8080, max_attempts: int = 50) -> int:
    """Find the first available TCP port starting from start_port."""
    for port in range(start_port, start_port + max_attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    return start_port


def run_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    open_browser: bool = False,
    adapter: Optional[ClimatologyAdapter] = None,
) -> None:
    """Start local climatology viewer server."""
    port = find_available_port(host, port)
    server_address = (host, port)

    def handler_factory(*args, **kwargs):
        return ClimatologyRequestHandler(*args, adapter=adapter, **kwargs)

    httpd = http.server.ThreadingHTTPServer(server_address, handler_factory)
    url = f"http://{host}:{port}/"
    print(f"\n Hurricane Climatology Viewer ready at {url}")
    print("Press Ctrl+C to stop the server.\n")

    if open_browser:
        import webbrowser
        webbrowser.open(url)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
    finally:
        httpd.server_close()


def main():
    """CLI entry point when server.py is executed directly."""
    parser = argparse.ArgumentParser(description="Hurricane Climatology Map Viewer")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Port to listen on (default: 8080)")
    parser.add_argument("--open", action="store_true", help="Automatically open browser on startup")
    args = parser.parse_args()

    run_server(host=args.host, port=args.port, open_browser=args.open)


if __name__ == "__main__":
    main()
