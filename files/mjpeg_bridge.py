#!/usr/bin/env python3
"""Serve K2 Pro snapshots on localhost:8080. Live video goes through go2rtc WebRTC."""

from __future__ import annotations

import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "127.0.0.1"
PORT = 8080
FRAME_URL = "http://127.0.0.1:1984/api/frame.jpeg?src=k2pro"
BOUNDARY = "k2frame"

latest_jpeg = b""
latest_lock = threading.Lock()
stop_event = threading.Event()


def fetch_snapshot() -> bytes:
    with urllib.request.urlopen(FRAME_URL, timeout=20) as resp:
        data = resp.read()
    if not data.startswith(b"\xff\xd8"):
        raise RuntimeError("go2rtc did not return a JPEG frame")
    return data


def set_latest(frame: bytes) -> None:
    global latest_jpeg
    with latest_lock:
        latest_jpeg = frame


def get_latest() -> bytes:
    with latest_lock:
        return latest_jpeg


def refresh_once() -> bytes:
    frame = fetch_snapshot()
    set_latest(frame)
    return frame


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def do_GET(self) -> None:
        if "snapshot" in self.path:
            self._send_snapshot()
        else:
            self._send_stream()

    def _current_frame(self) -> bytes:
        try:
            return refresh_once()
        except Exception:
            frame = get_latest()
            if frame:
                return frame
            raise

    def _send_snapshot(self) -> None:
        try:
            frame = self._current_frame()
        except Exception as exc:
            self.send_error(503, str(exc))
            return
        try:
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Content-Length", str(len(frame)))
            self.end_headers()
            self.wfile.write(frame)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return

    def _send_stream(self) -> None:
        self.send_response(200)
        self.send_header(
            "Content-Type", "multipart/x-mixed-replace; boundary=%s" % BOUNDARY
        )
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            while not stop_event.is_set():
                try:
                    frame = refresh_once()
                except Exception:
                    time.sleep(1.0)
                    continue
                header = (
                    "--%s\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n"
                    % (BOUNDARY, len(frame))
                ).encode("ascii")
                self.wfile.write(header)
                self.wfile.write(frame)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    try:
        server.serve_forever()
    finally:
        stop_event.set()
        server.server_close()


if __name__ == "__main__":
    main()
