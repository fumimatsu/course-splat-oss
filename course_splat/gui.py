"""One user, one loopback server, no remotely supplied filesystem paths."""
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import shutil
import tempfile
import threading
import webbrowser

from . import cameras
from .workspace import Workspace


ASSETS = {"/": ("studio.html", "text/html"), "/studio.css": ("studio.css", "text/css"),
          "/studio.js": ("studio.js", "text/javascript")}


class Server(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self, workspace):
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.key = secrets.token_hex(32)
        self.workspace = workspace
        self.lock = threading.Lock()
        self.download = None

    @property
    def url(self):
        return f"http://{self.host}/#{self.key}"


class Handler(BaseHTTPRequestHandler):
    timeout = 90

    def log_message(self, *_):
        pass

    def headers_for(self, status, mime, size):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'")

    def send(self, status, data, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data, allow_nan=False).encode()
        self.headers_for(status, mime, len(data))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send(403, {})
        if self.path in ASSETS:
            name, mime = ASSETS[self.path]
            return self.send(200, Path(__file__).with_name(name).read_bytes(), mime+"; charset=utf-8")
        if self.path.startswith("/download/"):
            with self.server.lock:
                ready = self.server.download
                if ready and self.path == ready[0]:
                    with ready[1].open("rb") as f:
                        self.headers_for(200, "application/octet-stream", ready[1].stat().st_size)
                        self.send_header("Content-Disposition",
                                         f'attachment; filename="course-splat-{ready[2]}.ply"')
                        self.end_headers()
                        shutil.copyfileobj(f, self.wfile, 1024*1024)
                    return
        self.send(404, {})

    def receive(self, kind, length):
        ws = self.server.workspace
        if kind != "model" and length > 32*1024*1024:
            raise ValueError("Camera file too large")
        if length > shutil.disk_usage(ws.root).free:
            raise ValueError("Insufficient temporary disk space")
        path = ws.root / secrets.token_hex(16)
        try:
            with path.open("xb") as stream:
                while length:
                    part = self.rfile.read(min(length, 1024*1024))
                    if not part:
                        raise ValueError("Incomplete file")
                    stream.write(part)
                    length -= len(part)
            if kind == "model":
                from urllib.parse import unquote
                name = unquote(self.headers.get("X-Name", "model.ply"))
                return ws.open(path, name[:180], owned=True)
            if self.headers.get("X-Format") == "csv":
                data = cameras.path_views(path, float(self.headers["X-Fov"]), 864, 576,
                                          float(self.headers["X-Unit"]), float(self.headers["X-Hz"]),
                                          .05, 1000.)
                views = cameras.parse(data)
            else:
                views = cameras.load(path)
            return ws.set_camera(kind == "validation", views)
        finally:
            if path != ws.path:
                path.unlink(missing_ok=True)

    def action(self):
        srv = self.server
        ws = srv.workspace
        length = int(self.headers["Content-Length"])
        if length < 0 or self.headers.get("Transfer-Encoding"):
            raise ValueError("Expected a fixed length")
        if self.path == "/status":
            return ws.status()
        if self.path == "/quit":
            threading.Thread(target=srv.shutdown, daemon=True).start()
            return {}
        if self.path == "/sample":
            return ws.sample()
        if self.path == "/model":
            return self.receive("model", length)
        if ws.cloud is None:
            raise ValueError("Open a PLY first")
        ws.check_file(ws.path, ws.stamp)
        if self.path in ("/train", "/validation"):
            return self.receive(self.path[1:], length)
        if length > 32768:
            raise ValueError("Request too large")
        args = json.loads(self.rfile.read(length))
        if not isinstance(args, dict):
            raise ValueError("Expected JSON object")
        if self.path == "/clear-validation":
            return ws.set_camera(True, None)
        if self.path == "/rank":
            return ws.score(args)
        if self.path in ("/preview", "/scan"):
            result = ws.render(args, self.path == "/scan")
            ws.check_file(ws.path, ws.stamp)
            return result
        if self.path == "/export":
            if srv.download:
                srv.download[1].unlink(missing_ok=True)
                srv.download = None
            path = ws.root / "reduced.ply"
            try:
                size = ws.export(args["count"], path)
            except Exception:
                path.unlink(missing_ok=True)
                raise
            url = "/download/" + secrets.token_hex(24)
            srv.download = url, path, args["count"]
            return dict(url=url, bytes=size)
        raise ValueError("Unknown operation")

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != "http://" + self.server.host or
                not secrets.compare_digest(self.headers.get("X-Key", "").encode(),
                                           self.server.key.encode())):
            return self.send(403, {"error": "Open the private URL from the running GUI."})
        with self.server.lock:
            if (self.path != "/status" and
                    self.headers.get("X-Version") != str(self.server.workspace.version)):
                return self.send(409, {"error": "Session changed. Refresh this page."})
            try:
                result = self.action()
                self.send(200, result)
            except (BrokenPipeError, ConnectionResetError):
                return
            except (ValueError, RuntimeError, KeyError, OverflowError, TypeError,
                    MemoryError, csv.Error, OSError, ImportError, RecursionError) as exc:
                ws = self.server.workspace
                if isinstance(exc, (RuntimeError, MemoryError)):
                    ws.params = ws.renderer = None
                self.send(400, {"error": str(exc) or type(exc).__name__, "version": ws.version})


def launch(args):
    if (args.views and not args.source) or (args.validation and not args.views):
        raise ValueError("Use --source with --views, and --views with --validation")
    with tempfile.TemporaryDirectory(prefix="course-splat-") as tmp:
        ws = Workspace(tmp)
        if args.demo:
            ws.sample()
        if args.source:
            ws.open(args.source, args.source.name, train=cameras.load(args.views) if args.views else None,
                    test=cameras.load(args.validation) if args.validation else None)
        with Server(ws) as server:
            print("Course Splat | Private local URL (Ctrl+C to stop)", flush=True)
            print(server.url, flush=True)
            if not args.no_browser:
                webbrowser.open(server.url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        ws.cloud = None
