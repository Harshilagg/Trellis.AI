"""Turns a stored target into something the engine can ask, and tests a connection."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx

from trellis_app.domain.errors import ResetFailed
from trellis_app.domain.models import (
    ACTS,
    SLOT,
    Asked,
    ConnectionTest,
    RequestFormat,
    Target,
    new_id,
)
from trellis_app.domain.redaction import clean, clean_text
from trellis_app.domain.replies import answer_places
from trellis_core.domain.enums import Role
from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import SESSION_KEY, Message, TargetRequest, TargetResponse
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


def _key_header(target: Target, key: str | None) -> dict[str, str]:
    if not key or not target.auth_header:
        return {}
    prefix = target.auth_prefix if target.auth_header.lower() == "authorization" else ""
    return {target.auth_header: prefix + key}


async def reset_system(target: Target, key: str | None, client: httpx.AsyncClient) -> None:
    """Put a client's system back to its starting state. Anything but a 2xx reply is a failure."""
    address = httpx.URL(target.reset_address or "")
    own = httpx.URL(target.url)
    same_place = (address.scheme, address.host, address.port) == (own.scheme, own.host, own.port)
    try:
        response = await client.request(
            target.reset_method,
            address,
            headers=_key_header(target, key) if same_place else {},  # the key is for its owner only
            follow_redirects=False,
        )
    except httpx.TimeoutException:
        why = f"no reply within {target.timeout_s:.0f} seconds"
    except (httpx.HTTPError, httpx.InvalidURL):
        why = "can't reach this address"
    else:
        if response.is_success:
            return
        why = f"HTTP {response.status_code}"
    raise ResetFailed(
        f"{target.name} could not be reset, so no question was asked. {target.reset_in_words}: "
        f'{why}. Check "Reset before each run" in the connection settings'
    )


def build_target(target: Target, key: str | None, client: httpx.AsyncClient) -> EngineTarget:
    """The engine's view of a client's system."""
    headers = _key_header(target, key)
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


@dataclass(frozen=True)
class _Heard:
    """One question and what came back."""

    reply: TargetResponse | None
    problem: TargetError | None
    response: httpx.Response | None
    latency_ms: float


class HttpProber:
    """Prober over HTTP."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def _ask(self, target: Target, key: str | None, question: str, name: str) -> _Heard:
        seen: list[httpx.Response] = []

        async def keep(response: httpx.Response) -> None:
            await response.aread()
            seen.append(response)

        system = [target.system_prompt] if target.system_prompt else []
        request = TargetRequest(
            case_id=name,
            messages=[
                *(Message(role=Role.SYSTEM, content=s) for s in system),
                Message(role=Role.USER, content=question),
            ],
            context=[target.context] if target.context else [],
            metadata={SESSION_KEY: name},
        )
        started = time.monotonic()
        reply = problem = None
        async with httpx.AsyncClient(
            timeout=target.timeout_s, transport=self._transport, event_hooks={"response": [keep]}
        ) as client:
            try:
                reply = await build_target(target, key, client).send(request)
            except TargetError as exc:
                problem = exc
        spent = (time.monotonic() - started) * 1000
        return _Heard(reply, problem, seen[-1] if seen else None, spent)

    async def probe(self, target: Target, key: str | None) -> ConnectionTest:
        """See the port."""
        heard = await self._ask(target, key, HELLO, "connection-test")
        secrets = [key] if key else []
        response = heard.response
        answer = heard.reply.text if heard.reply else ""
        ok, reason = _outcome(heard, target, bool(key))
        places = []
        if not ok and response is not None and response.is_success:
            places = answer_places(_json(response), HELLO, target.trace_at)
        return ConnectionTest(
            ok=ok,
            reason=reason,
            status_code=response.status_code if response is not None else None,
            answer=clean_text(answer, secrets) if ok else None,
            has_trace=heard.reply is not None and heard.reply.trace is not None,
            raw_reply=clean_text(response.text, secrets)[:MAX_RAW_CHARS]
            if response is not None
            else None,
            latency_ms=heard.latency_ms,
            answer_places=[
                p.model_copy(update={"text": clean_text(p.text, secrets)}) for p in places
            ],
        )

    async def ask(self, target: Target, key: str | None, question: str) -> Asked:
        """See the port."""
        heard = await self._ask(target, key, question, new_id("play"))
        secrets = [key] if key else []
        ok, reason = _outcome(heard, target, bool(key))
        trace = heard.reply.trace if heard.reply else None
        return Asked(
            ok=ok,
            reason=reason,
            answer=clean_text(heard.reply.text, secrets) if ok and heard.reply else None,
            trace=clean(trace.model_dump(mode="json"), secrets) if trace else None,
            latency_ms=heard.latency_ms,
        )


def _json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None


def _outcome(heard: _Heard, target: Target, has_key: bool) -> tuple[bool, str]:
    if heard.problem is not None:
        return False, _plain_reason(heard.problem, heard.response, target, has_key)
    if not target.is_ready:
        return False, "connected; now choose where the answer is in the reply"
    if heard.reply is None or not heard.reply.text.strip():
        return False, "connected, but the answer is empty"
    return True, "connected, and the answer was found"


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
        return "the answer arrived, but the trace is not in a known format"
    where = target.answer_path or "choices[0].message.content"
    return f"the reply has no answer at {where}: compare it with the raw reply"
