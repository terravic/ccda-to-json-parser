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
from typing import Dict, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))

from ccda_parser.dashboard_spec import MAPPING_SECTIONS, VOCABULARY_REGISTRY as CODE_SYSTEMS
from ccda_parser.visualizer import (
    _collect_workspace_documents,
    generate_workspace_dashboard_html,
)

CCDA_EXTENSIONS = (".xml", ".ccda", ".cda")
_DISCONNECT_ERRORS = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError)


def _safe_relpath(path: str, start: str) -> str:
    try:
        return os.path.relpath(path, start)
    except ValueError:
        return path


def snapshot_mtimes(samples_dir: str) -> Dict[str, float]:
    """Snapshot file mtimes in samples_dir without failing on concurrent deletes/renames."""
    if not os.path.isdir(samples_dir):
        return {}
    result: Dict[str, float] = {}
    try:
        names = sorted(os.listdir(samples_dir))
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


def generate_html_dashboard(output_file: str = "dashboard.html") -> str:
    """Generate the self-contained DESIGN.md-compliant HTML5 dashboard."""
    html_content = generate_workspace_dashboard_html(PROJECT_ROOT)
    out_abs = os.path.abspath(output_file)
    out_dir = os.path.dirname(out_abs)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_abs, "w", encoding="utf-8") as f:
        f.write(html_content)
    return _safe_relpath(out_abs, PROJECT_ROOT)


def serve_dashboard_sse(
    output_file: str,
    host: str = "127.0.0.1",
    port: int = 8765,
    stop_event: Optional[threading.Event] = None,
) -> None:
    """Serve dashboard.html over HTTP with live /events Server-Sent Events (SSE) refresh."""
    out_rel = generate_html_dashboard(output_file)
    samples_dir = os.path.join(PROJECT_ROOT, "samples")
    shutdown_flag = stop_event or threading.Event()
    cache_lock = threading.Lock()
    cache: Dict[str, object] = {"mtimes": None, "html_bytes": b"", "docs_json": "{}"}

    def get_cached_state() -> tuple:
        cur_mtimes = snapshot_mtimes(samples_dir)
        with cache_lock:
            if cache["mtimes"] != cur_mtimes:
                docs = _collect_workspace_documents(PROJECT_ROOT)
                cache["docs_json"] = json.dumps({"documents": docs}, ensure_ascii=False)
                cache["html_bytes"] = generate_workspace_dashboard_html(PROJECT_ROOT).encode("utf-8")
                cache["mtimes"] = cur_mtimes
            return cur_mtimes, cache["html_bytes"], cache["docs_json"]

    class DashboardSSEHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            return

        def do_GET(self) -> None:
            if self.path in ("/", "/dashboard.html", "/index.html") or self.path.startswith("/?"):
                try:
                    _, html_bytes, _ = get_cached_state()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html_bytes)))
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    self.wfile.write(html_bytes)
                except _DISCONNECT_ERRORS:
                    return
                return

            if self.path.startswith("/events"):
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.end_headers()

                    last_mtimes, _, init_msg = get_cached_state()
                    self.wfile.write(f"data: {init_msg}\n\n".encode("utf-8"))
                    self.wfile.flush()

                    while not shutdown_flag.is_set():
                        if shutdown_flag.wait(1.5):
                            break
                        cur_mtimes = snapshot_mtimes(samples_dir)
                        if cur_mtimes != last_mtimes:
                            last_mtimes, _, payload = get_cached_state()
                            self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
                            self.wfile.flush()
                        else:
                            self.wfile.write(b": heartbeat\n\n")
                            self.wfile.flush()
                except _DISCONNECT_ERRORS:
                    return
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
