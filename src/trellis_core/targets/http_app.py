"""Target for a client's own app endpoint: JSON body template in, JSONPath answer out."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

import httpx
from pydantic import Field

from trellis_core.domain.enums import Role
from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import SESSION_KEY, TargetRequest, TargetResponse, TokenUsage
from trellis_core.targets._factory import (
    TargetDeps,
    TargetSettings,
    parse_settings,
    secret_from_env,
)
from trellis_core.targets._http_errors import raise_for_status, transport_error
from trellis_core.targets._json_path import extract
from trellis_core.targets._messages import to_openai
from trellis_core.targets._traces import chosen_metadata, find_trace

PLACEHOLDERS = (
    "{{input}}", "{{context}}", "{{messages}}", "{{history}}", "{{case_id}}", "{{system}}",
    "{{metadata}}", "{{session_id}}",
)  # fmt: skip


def template_values(request: TargetRequest, metadata_keys: Sequence[str] = ()) -> dict[str, Any]:
    """Values available to body templates, keyed by placeholder."""
    users = [m.content for m in request.messages if m.role is Role.USER]
    said = [m for m in request.messages if m.role is not Role.SYSTEM]
    systems = [m.content for m in request.messages if m.role is Role.SYSTEM]
    return {
        "{{input}}": users[-1] if users else "",
        "{{context}}": list(request.context),
        "{{messages}}": to_openai(list(request.messages)),
        "{{history}}": to_openai(said[:-1]),  # everything before the question
        "{{case_id}}": request.case_id,
        "{{session_id}}": (request.metadata or {}).get(SESSION_KEY, request.case_id),
        "{{system}}": "\n".join(systems),
        "{{metadata}}": chosen_metadata(request, metadata_keys),
    }


def render_template(template: Any, values: dict[str, Any]) -> Any:
    """Recursively fill placeholders.

    A string that is exactly a placeholder is replaced by the raw value (so `{{context}}`
    stays a list); placeholders inside longer strings are substituted as text.
    """
    if isinstance(template, dict):
        return {key: render_template(value, values) for key, value in template.items()}
    if isinstance(template, list):
        return [render_template(item, values) for item in template]
    if isinstance(template, str):
        if template in values:
            return values[template]
        for placeholder, value in values.items():
            if placeholder in template:
                template = template.replace(placeholder, _as_text(value))
        return template
    return template


def _as_text(value: Any) -> str:
    return "\n\n".join(map(str, value)) if isinstance(value, list) else str(value)


class HttpAppTarget:
    """Calls a client's application endpoint the way its own frontend would."""

    def __init__(
        self,
        name: str,
        client: httpx.AsyncClient,
        url: str,
        body_template: dict[str, Any],
        answer_path: str,
        headers: dict[str, str] | None = None,
        usage_paths: dict[str, str] | None = None,
        trace_path: str | None = None,
        metadata_keys: Sequence[str] = (),
        method: str = "POST",
    ) -> None:
        """usage_paths maps "input_tokens"/"output_tokens" to paths in the response."""
        self._name = name
        self._client = client
        self._url = url
        self._template = body_template
        self._answer_path = answer_path
        self._headers = headers or {}
        self._usage_paths = usage_paths or {}
        self._trace_path = trace_path
        self._metadata_keys = tuple(metadata_keys)
        self._method = method

    @property
    def name(self) -> str:
        """Target name from config."""
        return self._name

    async def send(self, request: TargetRequest) -> TargetResponse:
        """Send the rendered body (as query parameters for GET) and pick the answer."""
        body = render_template(self._template, template_values(request, self._metadata_keys))
        try:
            response = await self._client.request(
                self._method,
                self._url,
                json=None if self._method == "GET" else body,
                params=body if self._method == "GET" else None,
                headers=self._headers,
            )
        except httpx.HTTPError as exc:
            raise transport_error(exc, self._name) from exc
        raise_for_status(response, self._name)
        try:
            data = response.json()
        except ValueError as exc:
            raise TargetError(f"{self._name}: response is not JSON") from exc
        answer = extract(data, self._answer_path)
        trace = find_trace(data, self._trace_path, self._name)
        return TargetResponse(text=str(answer), usage=self._usage(data), trace=trace)

    def _usage(self, data: Any) -> TokenUsage | None:
        if not self._usage_paths:
            return None
        counts = {field: int(extract(data, path)) for field, path in self._usage_paths.items()}
        return TokenUsage(**counts)


class HttpAppSettings(TargetSettings):
    """Config block for type: http_app. Header values come from env vars."""

    url: str
    body_template: dict[str, Any]
    answer_path: str
    headers_env: dict[str, str] = Field(default_factory=dict)
    usage_paths: dict[str, str] = Field(default_factory=dict)
    trace_path: str | None = None  # where the response carries a Trellis trace
    method: Literal["GET", "POST", "PUT", "PATCH"] = "POST"
    metadata_keys: list[str] = Field(default_factory=list)  # what {{metadata}} may hold


def build_http_app(name: str, raw: Mapping[str, Any], deps: TargetDeps) -> HttpAppTarget:
    """TargetBuilder for a client's own HTTP app."""
    settings = parse_settings(HttpAppSettings, name, raw)
    owner = f"target '{name}'"
    headers = {
        h: secret_from_env(deps.env, v, owner) or "" for h, v in settings.headers_env.items()
    }
    return HttpAppTarget(
        name=name,
        client=deps.client,
        url=settings.url,
        body_template=settings.body_template,
        answer_path=settings.answer_path,
        headers=headers,
        usage_paths=settings.usage_paths,
        trace_path=settings.trace_path,
        metadata_keys=settings.metadata_keys,
        method=settings.method,
    )
