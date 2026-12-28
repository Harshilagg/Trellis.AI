"""A target that gives prepared replies, so the right score is known before the run."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import TargetRequest, TargetResponse


class ScriptedTarget:
    """Answers each case id with the reply prepared for it."""

    def __init__(self, name: str, replies: Mapping[str, TargetResponse]) -> None:
        self._name = name
        self._replies = replies

    @property
    def name(self) -> str:
        return self._name

    async def send(self, request: TargetRequest) -> TargetResponse:
        try:
            return self._replies[request.case_id]
        except KeyError:
            raise TargetError(f"no reply prepared for {request.case_id}") from None


@contextmanager
def serve(
    reply: Callable[[dict[str, Any], Mapping[str, str]], tuple[int, Any]],
) -> Iterator[str]:
    """A client's system on this computer: `reply(body, headers)` gives (status, JSON)."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            status, data = reply(body, {k.lower(): v for k, v in self.headers.items()})
            content = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/chat"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
