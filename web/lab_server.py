"""Loopback HTTP server for local SPA measurements; supports gzip and static 404s."""

import argparse
import gzip
import mimetypes
from functools import lru_cache, partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


@lru_cache(maxsize=96)
def encoded(path, mtime):
    return gzip.compress(path.read_bytes(), compresslevel=6, mtime=0)


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, site, dist, **kwargs):
        self.site = site
        self.dist = dist
        super().__init__(*args, **kwargs)

    def do_GET(self):
        name = unquote(urlsplit(self.path).path).lstrip("/")
        if name.startswith(("blobs/", "versions/")) or name == "current.json":
            root = self.site
        else:
            root = self.dist
            if not name or (not name.startswith("assets/") and "." not in name):
                name = "index.html"
        file = (root / name).resolve()
        if not file.is_relative_to(root) or not file.is_file():
            return self.send_error(404)
        zipped = "gzip" in self.headers.get("Accept-Encoding", "")
        data = encoded(file, file.stat().st_mtime_ns) if zipped else file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(file)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Vary", "Accept-Encoding")
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if name.startswith(
            ("blobs/", "assets/")) else "no-cache")
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, _format, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--port", type=int, default=4173)
    args = parser.parse_args()
    handler = partial(Handler, site=args.site.resolve(), dist=args.dist.resolve())
    ThreadingHTTPServer(("127.0.0.1", args.port), handler).serve_forever()
