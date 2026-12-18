#!/usr/bin/env python3
"""
Standalone & Live SSE Dashboard Generator for HL7 C-CDA to JSON Parser.

Emits a self-contained DESIGN.md-compliant `dashboard.html` at the project root
(or a specified path) populated with empirical workspace datasets, provenance
citations, validation checks, 2D quantitative plots, heatmaps, SVG relationship
node maps, and 3D pharmacotherapy structures. Also supports `--serve` HTTP + SSE
live workspace streaming.
"""

import argparse
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, NamedTuple, Optional
from urllib.parse import urlsplit

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))

from ccda_parser.utils.xml_utils import CCDA_FILE_EXTENSIONS, safe_relpath as _safe_relpath
from ccda_parser.visualizer import (
    collect_workspace_documents,
    generate_workspace_dashboard_html,
)


class _DashboardState(NamedTuple):
    mtimes: Dict[str, float]
    html_bytes: bytes
    sse_bytes: bytes


class _DashboardCache:
    """Thread-safe cache of rendered dashboard HTML and pre-encoded SSE payloads."""

    def __init__(self, samples_dir: str, initial_state: _DashboardState, project_root: str = PROJECT_ROOT):
        self.samples_dir = samples_dir
        self.project_root = project_root
        self._lock = threading.Lock()
        self._state = initial_state

    def get_or_refresh(self, current_mtimes: Optional[Dict[str, float]] = None) -> _DashboardState:
        mtimes = snapshot_mtimes(self.samples_dir) if current_mtimes is None else current_mtimes
        with self._lock:
            if self._state.mtimes != mtimes:
                self._state = _build_dashboard_state(mtimes, project_root=self.project_root)
            return self._state


class _DashboardSSEHandler(BaseHTTPRequestHandler):
    cache: _DashboardCache
    shutdown_flag: threading.Event

    def log_message(self, fmt: str, *args) -> None:
        return

    def _serve_html(self) -> None:
        try:
            state = self.cache.get_or_refresh()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(state.html_bytes)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(state.html_bytes)
        except (OSError, ValueError):
            return

    def _serve_sse_events(self) -> None:
        try:
            if self.connection is not None:
                self.connection.settimeout(10.0)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            state = self.cache.get_or_refresh()
            last_mtimes = state.mtimes
            self.wfile.write(state.sse_bytes)
            self.wfile.flush()

            while not self.shutdown_flag.wait(1.5):
                cur_mtimes = snapshot_mtimes(self.cache.samples_dir)
                if cur_mtimes == last_mtimes:
                    self.wfile.write(b": heartbeat\n\n")
                else:
                    state = self.cache.get_or_refresh(cur_mtimes)
                    last_mtimes = state.mtimes
                    self.wfile.write(state.sse_bytes)
                self.wfile.flush()
        except (OSError, ValueError):
            return

    def do_GET(self) -> None:
        req_path = urlsplit(self.path).path
        if req_path in ("/", "/dashboard.html", "/index.html"):
            self._serve_html()
            return
        if req_path == "/events":
            self._serve_sse_events()
            return
        self.send_error(404, "Not Found")


def snapshot_mtimes(samples_dir: str) -> Dict[str, float]:
    """Snapshot file mtimes in samples_dir without failing on concurrent deletes/renames."""
    try:
        names = os.listdir(samples_dir)
    except OSError:
        return {}
    result: Dict[str, float] = {}
    for fn in names:
        if not fn.lower().endswith(CCDA_FILE_EXTENSIONS):
            continue
        try:
            result[fn] = os.path.getmtime(os.path.join(samples_dir, fn))
        except OSError:
            continue
    return result


def _write_dashboard_bytes(output_file: str, html_bytes: bytes) -> str:
    out_abs = os.path.abspath(output_file)
    out_dir = os.path.dirname(out_abs) or "."
    os.makedirs(out_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=out_dir, prefix=".dashboard_", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(html_bytes)
        os.replace(tmp_path, out_abs)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    return _safe_relpath(out_abs, PROJECT_ROOT)


def _build_dashboard_state(mtimes: Dict[str, float], project_root: str = PROJECT_ROOT) -> _DashboardState:
    docs = collect_workspace_documents(project_root)
    html_bytes = generate_workspace_dashboard_html(project_root, documents=docs).encode("utf-8")
    docs_json = json.dumps({"documents": docs}, ensure_ascii=False)
    sse_bytes = f"data: {docs_json}\n\n".encode("utf-8")
    return _DashboardState(mtimes=mtimes, html_bytes=html_bytes, sse_bytes=sse_bytes)


def generate_html_dashboard(output_file: str = "dashboard.html") -> str:
    """Generate the self-contained DESIGN.md-compliant HTML5 dashboard."""
    html_bytes = generate_workspace_dashboard_html(PROJECT_ROOT).encode("utf-8")
    return _write_dashboard_bytes(output_file, html_bytes)


def serve_dashboard_sse(
    output_file: str,
    host: str = "127.0.0.1",
    port: int = 8765,
    stop_event: Optional[threading.Event] = None,
) -> None:
    """Serve dashboard.html over HTTP with live /events Server-Sent Events (SSE) refresh."""
    samples_dir = os.path.join(PROJECT_ROOT, "samples")
    shutdown_flag = stop_event or threading.Event()

    initial_state = _build_dashboard_state(snapshot_mtimes(samples_dir), project_root=PROJECT_ROOT)
    out_rel = _write_dashboard_bytes(output_file, initial_state.html_bytes)
    cache = _DashboardCache(samples_dir, initial_state, project_root=PROJECT_ROOT)

    class _BoundHandler(_DashboardSSEHandler):
        pass

    _BoundHandler.cache = cache
    _BoundHandler.shutdown_flag = shutdown_flag

    server = ThreadingHTTPServer((host, port), _BoundHandler)
    server.timeout = 0.5
    print(f"Dashboard emitted to {out_rel}")
    print(f"Serving live SSE dashboard at http://{host}:{port}/dashboard.html")
    try:
        while not shutdown_flag.is_set():
            server.handle_request()
    except KeyboardInterrupt:
        pass
    finally:
        shutdown_flag.set()
        server.server_close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate standalone DESIGN.md-compliant dashboard.html or serve over HTTP + SSE."
    )
    parser.add_argument(
        "output",
        nargs="?",
        default=os.path.join(PROJECT_ROOT, "dashboard.html"),
        help="Target HTML file path (default: ./dashboard.html)",
    )
    parser.add_argument(
        "--serve",
        action="store_true",
        help="Start HTTP server with /events Server-Sent Events live refresh.",
    )
    parser.add_argument("--port", type=int, default=8765, help="HTTP port when --serve is enabled.")
    args = parser.parse_args()

    if args.serve:
        serve_dashboard_sse(args.output, port=args.port)
        return 0

    out_path = generate_html_dashboard(args.output)
    print(f"Interactive Dashboard generated at: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
