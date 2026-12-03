"""Minimal backend for ghostwater-nightwatch — a KiroCrew app.

Run with: python backend/server.py
Or let KiroCrew manage it via the app manifest backend section.
"""
import json
import os
import sys

from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = int(os.environ.get("PORT", 9100))
APP_NAME = os.environ.get("KIROCREW_APP_NAME", "ghostwater-nightwatch")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            self._json(200, {"status": "ok", "app": APP_NAME})
        elif self.path == "/api/apps/ghostwater-nightwatch/status":
            self._json(200, {"app": APP_NAME, "version": "0.1.0"})
        else:
            self._json(404, {"error": "not found"})

    def _json(self, code, data):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def log_message(self, *args):
        pass


class Server(HTTPServer):
    """The listener, with the address-reuse flag bound to the platform.

    ``HTTPServer`` hardcodes ``allow_reuse_address = 1``. On POSIX that only
    waives TIME_WAIT, but on Windows ``SO_REUSEADDR`` also lets a socket bind a
    port that already has a LIVE listener, so a second copy of this backend
    would start successfully and the two would split incoming requests.
    Kiro Crew decides a port collision happened by seeing the child die on its
    initial bind, so that bind has to be allowed to fail.
    """

    allow_reuse_address = not sys.platform.startswith("win")


if __name__ == "__main__":
    print(f"{APP_NAME} backend on port {PORT}")
    Server(("127.0.0.1", PORT), Handler).serve_forever()
