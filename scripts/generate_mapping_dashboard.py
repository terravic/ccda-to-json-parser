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
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, List, NamedTuple, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))

from ccda_parser.utils.xml_utils import CCDA_FILE_EXTENSIONS, safe_relpath as _safe_relpath
from ccda_parser.visualizer import (
    collect_workspace_documents,
    generate_workspace_dashboard_html,
)

CCDA_EXTENSIONS = CCDA_FILE_EXTENSIONS
_DISCONNECT_ERRORS = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError)


class _DashboardState(NamedTuple):
    mtimes: Dict[str, float]
    html_bytes: bytes
    docs_json: str


def snapshot_mtimes(samples_dir: str) -> Dict[str, float]:
    """Snapshot file mtimes in samples_dir without failing on concurrent deletes/renames."""
    if not os.path.isdir(samples_dir):
        return {}
    result: Dict[str, float] = {}
    try:
        names = os.listdir(samples_dir)
    except OSError:
        return {}
    for fn in names:
        if not fn.lower().endswith(CCDA_EXTENSIONS):
            continue
        try:
            result[fn] = os.path.getmtime(os.path.join(samples_dir, fn))
        except OSError:
            continue
    return result


def _write_dashboard_file(output_file: str, html_content: str) -> str:
    out_abs = os.path.abspath(output_file)
    out_dir = os.path.dirname(out_abs)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_abs, "w", encoding="utf-8") as f:
        f.write(html_content)
    return _safe_relpath(out_abs, PROJECT_ROOT)


def _build_dashboard_state(mtimes: Dict[str, float]) -> _DashboardState:
    docs = collect_workspace_documents(PROJECT_ROOT)
    html_content = generate_workspace_dashboard_html(PROJECT_ROOT, documents=docs)
    docs_json = json.dumps({"documents": docs}, ensure_ascii=False)
    return _DashboardState(mtimes=mtimes, html_bytes=html_content.encode("utf-8"), docs_json=docs_json)


def generate_html_dashboard(output_file: str = "dashboard.html") -> str:
    """Generate the self-contained DESIGN.md-compliant HTML5 dashboard."""
    html_content = generate_workspace_dashboard_html(PROJECT_ROOT)
    return _write_dashboard_file(output_file, html_content)


def serve_dashboard_sse(
    output_file: str,
    host: str = "127.0.0.1",
    port: int = 8765,
    stop_event: Optional[threading.Event] = None,
) -> None:
    """Serve dashboard.html over HTTP with live /events Server-Sent Events (SSE) refresh."""
    samples_dir = os.path.join(PROJECT_ROOT, "samples")
    shutdown_flag = stop_event or threading.Event()
    cache_lock = threading.Lock()

    initial_state = _build_dashboard_state(snapshot_mtimes(samples_dir))
    out_rel = _write_dashboard_file(output_file, initial_state.html_bytes.decode("utf-8"))
    cached_state: List[_DashboardState] = [initial_state]

    def load_or_refresh_state(current_mtimes: Optional[Dict[str, float]] = None) -> _DashboardState:
        mtimes = snapshot_mtimes(samples_dir) if current_mtimes is None else current_mtimes
        with cache_lock:
            if cached_state[0].mtimes != mtimes:
                cached_state[0] = _build_dashboard_state(mtimes)
            return cached_state[0]

    class DashboardSSEHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            return

        def _serve_html(self) -> None:
            try:
                state = load_or_refresh_state()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(state.html_bytes)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(state.html_bytes)
            except _DISCONNECT_ERRORS:
                return

        def _serve_sse_events(self) -> None:
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()

                state = load_or_refresh_state()
                last_mtimes = state.mtimes
                self.wfile.write(f"data: {state.docs_json}\n\n".encode("utf-8"))
                self.wfile.flush()

                while not shutdown_flag.is_set():
                    if shutdown_flag.wait(1.5):
                        break
                    cur_mtimes = snapshot_mtimes(samples_dir)
                    if cur_mtimes != last_mtimes:
                        state = load_or_refresh_state(cur_mtimes)
                        last_mtimes = state.mtimes
                        self.wfile.write(f"data: {state.docs_json}\n\n".encode("utf-8"))
                        self.wfile.flush()
                    else:
                        self.wfile.write(b": heartbeat\n\n")
                        self.wfile.flush()
            except _DISCONNECT_ERRORS:
                return

        def do_GET(self) -> None:
            if self.path in ("/", "/dashboard.html", "/index.html") or self.path.startswith("/?"):
                self._serve_html()
                return
            if self.path.startswith("/events"):
                self._serve_sse_events()
                return
            self.send_error(404, "Not Found")

    server = ThreadingHTTPServer((host, port), DashboardSSEHandler)
    print(f"Dashboard emitted to {out_rel}")
    print(f"Serving live SSE dashboard at http://{host}:{port}/dashboard.html")
    try:
        server.serve_forever()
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
