#!/usr/bin/env python3
"""Serve the K2 Pro camera as MJPEG on localhost:8080 for Fluidd/nginx."""

from __future__ import annotations

import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "127.0.0.1"
PORT = 8080
FRAME_URL = "http://127.0.0.1:1984/api/frame.jpeg?src=k2pro&cache=1s"
RTSP_URL = "rtsp://127.0.0.1:8554/k2pro"
BOUNDARY = "k2frame"

latest_jpeg = b""
latest_lock = threading.Lock()
clients = 0
clients_lock = threading.Lock()
ffmpeg_proc = None
ffmpeg_lock = threading.Lock()
stop_event = threading.Event()


def fetch_snapshot() -> bytes:
    with urllib.request.urlopen(FRAME_URL, timeout=20) as resp:
        return resp.read()


def set_latest(frame: bytes) -> None:
    global latest_jpeg
    if frame.startswith(b"\xff\xd8"):
        with latest_lock:
            latest_jpeg = frame


def get_latest() -> bytes:
    with latest_lock:
        return latest_jpeg


def start_ffmpeg() -> None:
    global ffmpeg_proc
    with ffmpeg_lock:
        if ffmpeg_proc and ffmpeg_proc.poll() is None:
            return
        ffmpeg_proc = subprocess.Popen(
            [
                "/usr/bin/ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-rtsp_transport",
                "tcp",
                "-fflags",
                "nobuffer",
                "-i",
                RTSP_URL,
                "-an",
                "-r",
                "8",
                "-q:v",
                "6",
                "-f",
                "image2pipe",
                "-vcodec",
                "mjpeg",
                "-",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        threading.Thread(target=read_ffmpeg, args=(ffmpeg_proc,), daemon=True).start()


def stop_ffmpeg() -> None:
    global ffmpeg_proc
    with ffmpeg_lock:
        proc = ffmpeg_proc
        ffmpeg_proc = None
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


def read_ffmpeg(proc: subprocess.Popen) -> None:
    buf = b""
    stdout = proc.stdout
    if stdout is None:
        return
    while not stop_event.is_set():
        chunk = stdout.read(4096)
        if not chunk:
            break
        buf += chunk
        while True:
            start = buf.find(b"\xff\xd8")
            end = buf.find(b"\xff\xd9")
            if start == -1 or end == -1 or end < start:
                if start > 0:
                    buf = buf[start:]
                break
            frame = buf[start : end + 2]
            buf = buf[end + 2 :]
            set_latest(frame)


def snapshot_loop() -> None:
    while not stop_event.is_set():
        with clients_lock:
            active = clients
        if active <= 0 and get_latest():
            time.sleep(1.0)
            continue
        try:
            if active > 0:
                start_ffmpeg()
                time.sleep(0.12)
                if not get_latest():
                    set_latest(fetch_snapshot())
            else:
                set_latest(fetch_snapshot())
                time.sleep(2.0)
        except Exception:
            time.sleep(1.0)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def do_GET(self) -> None:
        action = "stream"
        if "snapshot" in self.path:
            action = "snapshot"
        if action == "snapshot":
            self._send_snapshot()
        else:
            self._send_stream()

    def _send_snapshot(self) -> None:
        try:
            frame = get_latest() or fetch_snapshot()
            set_latest(frame)
        except Exception as exc:
            self.send_error(503, str(exc))
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(frame)))
        self.end_headers()
        self.wfile.write(frame)

    def _send_stream(self) -> None:
        global clients
        with clients_lock:
            clients += 1
        start_ffmpeg()
        self.send_response(200)
        self.send_header(
            "Content-Type", "multipart/x-mixed-replace; boundary=%s" % BOUNDARY
        )
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            last = b""
            idle = 0
            while not stop_event.is_set():
                frame = get_latest()
                if not frame:
                    try:
                        frame = fetch_snapshot()
                        set_latest(frame)
                    except Exception:
                        time.sleep(0.3)
                        continue
                if frame == last:
                    idle += 1
                    if idle > 40:
                        try:
                            frame = fetch_snapshot()
                            set_latest(frame)
                        except Exception:
                            pass
                        idle = 0
                    else:
                        time.sleep(0.05)
                        continue
                last = frame
                idle = 0
                header = (
                    "--%s\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n"
                    % (BOUNDARY, len(frame))
                ).encode("ascii")
                self.wfile.write(header)
                self.wfile.write(frame)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
                time.sleep(0.12)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        finally:
            with clients_lock:
                clients -= 1
                remaining = clients
            if remaining <= 0:
                stop_ffmpeg()


def main() -> None:
    threading.Thread(target=snapshot_loop, daemon=True).start()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    try:
        server.serve_forever()
    finally:
        stop_event.set()
        stop_ffmpeg()
        server.server_close()


if __name__ == "__main__":
    main()
