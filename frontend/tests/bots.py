"""Plays the systems that the browser tests connect. Standard library only."""

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PASSAGE = {"id": "refunds#2", "text": "Refunds take 5 days."}


class Bot(BaseHTTPRequestHandler):
    """A few systems, one for each path."""

    def do_GET(self) -> None:
        """Say that the tests can start."""
        self._send(200, {"up": True})

    def do_POST(self) -> None:
        """Answer as the system at this path."""
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        question = body.get("question", "")
        if self.path == "/locked" and self.headers.get("authorization") != "Bearer right-key-123":
            return self._send(401, {"error": "no"})
        if self.path == "/down":
            return self._send(503, {"error": "busy"})
        if self.path == "/slow":
            time.sleep(2)
        if self.path == "/unclear":
            return self._send(200, {"said": "Hello from the desk", "note": "Served with care"})
        if "html" in question:
            return self._send(200, {"reply": "<img src=x onerror=alert(1)><b>bold</b>"})
        steps = [
            {"type": "retrieved", "passages": [PASSAGE]},
            {"type": "tool_call", "name": "find_order", "arguments": {"order": 7}},
        ]
        self._send(200, {"reply": f"You asked: {question}", "steps": steps})

    def _send(self, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_: object) -> None:
        """Keep the test output short."""


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Bot).serve_forever()
