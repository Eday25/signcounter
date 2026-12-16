"""Stdlib HTTP server. Run: python3 -m app.server [port]  (default 8765)
Mock mode by default; SIGNSPEAK_MODE=live only after real docs + key."""
from __future__ import annotations

import base64
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .service import ConsentRequired, CounterService

ROOT = Path(__file__).resolve().parent.parent
SERVICE = CounterService()
MAX_BODY = 25 * 1024 * 1024  # 25 MB upload cap


class Handler(BaseHTTPRequestHandler):
    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path in ("/", "/index.html"):
            page = (ROOT / "static" / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
        elif self.path == "/api/health":
            self._json(200, {"ok": True, "adapter": SERVICE.adapter.name,
                             "quota": SERVICE.quota.status()})
        elif self.path.startswith("/api/phrases"):
            cat = self.path.split("category=")[-1] if "category=" in self.path else "general"
            self._json(200, SERVICE.phrases(cat))
        elif self.path == "/api/ticket":
            self._json(200, SERVICE.ticket())
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_BODY:
            return self._json(413, {"error": "clip too large; trim to <=2 minutes"})
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/transcribe":
                clip = base64.b64decode(data.get("clip_base64", ""))
                turn = SERVICE.transcribe(
                    clip, data.get("filename", ""),
                    float(data.get("duration_sec", 6)),
                    consent=bool(data.get("consent")))
                self._json(200, turn)
            elif self.path == "/api/reply":
                self._json(200, SERVICE.staff_reply(data.get("text", "")))
            elif self.path == "/api/queue":
                self._json(200, {"queue_number": SERVICE.next_queue()})
            elif self.path == "/api/reset":
                SERVICE.reset()
                self._json(200, {"ok": True})
            else:
                self._json(404, {"error": "not found"})
        except ConsentRequired as e:
            self._json(400, {"error": str(e)})
        except Exception as e:  # surface quota/config errors to UI, never fake success
            self._json(400, {"error": f"{type(e).__name__}: {e}"})

    def log_message(self, *args):  # keep demo logs clean; no video/content logged
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"SignCounter ({SERVICE.adapter.name} mode) http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
