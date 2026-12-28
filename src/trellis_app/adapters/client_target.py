"""Turns a stored target into something the engine can ask, and tests a connection."""

from __future__ import annotations

import time
from typing import Any

import httpx

from trellis_app.domain.models import (
    ACTS,
    SLOT,
    ConnectionTest,
    RequestFormat,
    Target,
)
from trellis_app.domain.redaction import clean_text
from trellis_core.domain.enums import Role
from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import SESSION_KEY, Message, TargetRequest
from trellis_core.ports.evaluation import Target as EngineTarget
from trellis_core.targets.http_app import HttpAppTarget
from trellis_core.targets.openai_compatible import OpenAICompatibleTarget

CHAT_PATH = "/chat/completions"
HELLO = "Hello! What can you help me with?"
MAX_RAW_CHARS = 4000
_CORE_SLOTS = {
    "question": "{{input}}", "history": "{{history}}", "session_id": "{{session_id}}",
    "system_prompt": "{{system}}", "context": "{{context}}",
}  # fmt: skip


def _to_core(template: Any) -> Any:
    """Our {slots} as the engine's {{placeholders}}."""
    if isinstance(template, dict):
        return {k: _to_core(v) for k, v in template.items()}
    if isinstance(template, list):
        return [_to_core(v) for v in template]
    if isinstance(template, str):
        return SLOT.sub(lambda m: _CORE_SLOTS.get(m[1], m[0]), template)
    return template


def build_target(target: Target, key: str | None, client: httpx.AsyncClient) -> EngineTarget:
    """The engine's view of a client's system."""
    headers: dict[str, str] = {}
    if key and target.auth_header:
        prefix = target.auth_prefix if target.auth_header.lower() == "authorization" else ""
        headers[target.auth_header] = prefix + key
    if target.request_format is RequestFormat.OPENAI:
        return OpenAICompatibleTarget(
            name=target.name,
            client=client,
            base_url=target.url.rstrip("/").removesuffix(CHAT_PATH),
            model=target.model or "",
            headers=headers,
            trace_path=target.trace_at or "",
        )
    return HttpAppTarget(
        name=target.name,
        client=client,
        url=target.url,
        body_template=_to_core(target.request_template),
        answer_path=target.answer_path or "",
        headers=headers,
        trace_path=target.trace_at,
        method=target.method,
    )


def attempts(target: Target) -> int:
    """Asking an agent twice could make it act twice, so only other systems get a retry."""
    return 1 if target.kind in ACTS else 2


class HttpProber:
    """Prober over HTTP."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def probe(self, target: Target, key: str | None) -> ConnectionTest:
        """See the port."""
        seen: list[httpx.Response] = []

        async def keep(response: httpx.Response) -> None:
            await response.aread()
            seen.append(response)

        system = [target.system_prompt] if target.system_prompt else []
        request = TargetRequest(
            case_id="connection-test",
            messages=[
                *(Message(role=Role.SYSTEM, content=s) for s in system),
                Message(role=Role.USER, content=HELLO),
            ],
            context=[target.context] if target.context else [],
            metadata={SESSION_KEY: "connection-test"},
        )
        started = time.monotonic()
        problem: TargetError | None = None
        answer = None
        has_trace = False
        async with httpx.AsyncClient(
            timeout=target.timeout_s, transport=self._transport, event_hooks={"response": [keep]}
        ) as client:
            try:
                reply = await build_target(target, key, client).send(request)
                answer, has_trace = reply.text, reply.trace is not None
            except TargetError as exc:
                problem = exc
        secrets = [key] if key else []
        response = seen[-1] if seen else None
        raw = clean_text(response.text, secrets)[:MAX_RAW_CHARS] if response is not None else None
        if problem is None and not (answer or "").strip():
            reason, ok = "connected, but the answer is empty", False
        elif problem is None:
            reason, ok = "connected, and the answer was found", True
        else:
            reason, ok = _plain_reason(problem, response, target, bool(key)), False
        return ConnectionTest(
            ok=ok,
            reason=reason,
            status_code=response.status_code if response is not None else None,
            answer=clean_text(answer, secrets) if ok and answer else None,
            has_trace=has_trace,
            raw_reply=raw,
            latency_ms=(time.monotonic() - started) * 1000,
        )


def _plain_reason(
    problem: TargetError, response: httpx.Response | None, target: Target, has_key: bool
) -> str:
    """Why it failed, for someone who doesn't write code."""
    if response is None:
        if isinstance(problem.__cause__, httpx.TimeoutException):
            return f"no reply within {target.timeout_s:.0f} seconds"
        return "can't reach this address: check the URL, and that the system is running"
    code = response.status_code
    if code in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
        what = "the key was refused" if has_key else "a key is needed, and none is saved"
        return f"{what} (HTTP {code})"
    if code == httpx.codes.NOT_FOUND:
        return "the server is there, but nothing is at this address (HTTP 404)"
    if code == httpx.codes.TOO_MANY_REQUESTS:
        return "the system says it gets too many requests (HTTP 429): try later"
    if code >= httpx.codes.INTERNAL_SERVER_ERROR:
        return f"the system had an error of its own (HTTP {code})"
    if not response.is_success:
        return f"the system did not accept the request (HTTP {code}): see the raw reply"
    try:
        response.json()
    except ValueError:
        return "the reply is not JSON"
    if "invalid trace" in str(problem):
        return "the answer arrived, but the trace is not in a format Trellis knows"
    where = target.answer_path or "choices[0].message.content"
    return f"the reply has no answer at {where}: compare it with the raw reply"
