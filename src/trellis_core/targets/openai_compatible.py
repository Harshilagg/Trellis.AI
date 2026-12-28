"""Target for any OpenAI-compatible /chat/completions endpoint (OpenAI, vLLM, Ollama, LiteLLM)."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

import httpx
from pydantic import Field

from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import TargetRequest, TargetResponse, TokenUsage, ToolSpec
from trellis_core.targets._factory import (
    TargetDeps,
    TargetSettings,
    parse_settings,
    secret_from_env,
)
from trellis_core.targets._http_errors import raise_for_status, transport_error
from trellis_core.targets._messages import to_openai, with_context
from trellis_core.targets._traces import (
    TRACE_KEY,
    chosen_metadata,
    find_trace,
    requested_tools,
)


class OpenAICompatibleTarget:
    """Sends each case as a chat completion request and returns the assistant message."""

    def __init__(
        self,
        name: str,
        client: httpx.AsyncClient,
        base_url: str,
        model: str,
        api_key: str | None = None,
        params: dict[str, Any] | None = None,
        metadata_keys: Sequence[str] = (),
        headers: Mapping[str, str] | None = None,
        trace_path: str = TRACE_KEY,
    ) -> None:
        """headers: for systems that take their key in another header than Authorization."""
        self._name = name
        self._client = client
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._model = model
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._headers.update(headers or {})
        self._trace_path = trace_path
        self._params = params or {}
        self._metadata_keys = tuple(metadata_keys)

    @property
    def name(self) -> str:
        """Target name from config."""
        return self._name

    def _payload(self, request: TargetRequest) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": to_openai(with_context(request)),
            **self._params,
        }
        if request.tools:
            payload["tools"] = [_tool_to_openai(t) for t in request.tools]
        if metadata := chosen_metadata(request, self._metadata_keys):
            payload["metadata"] = metadata
        return payload

    async def send(self, request: TargetRequest) -> TargetResponse:
        """POST the chat request and parse the first choice."""
        try:
            response = await self._client.post(
                self._url, json=self._payload(request), headers=self._headers
            )
        except httpx.HTTPError as exc:
            raise transport_error(exc, self._name) from exc
        raise_for_status(response, self._name)
        return _parse_completion(response, self._name, self._model, self._trace_path)


def _tool_to_openai(tool: ToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters or {"type": "object", "properties": {}},
        },
    }


def _parse_completion(
    response: httpx.Response, target_name: str, model: str, trace_path: str
) -> TargetResponse:
    """Extract text (or serialized tool calls) and token usage from a completion."""
    try:
        body = response.json()
        message = body["choices"][0]["message"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise TargetError(f"{target_name}: unexpected response shape") from exc
    text = message.get("content") or ""
    if not text and message.get("tool_calls"):
        text = json.dumps(message["tool_calls"], ensure_ascii=False)
    usage = body.get("usage") or {}
    token_usage = (
        TokenUsage(
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
        )
        if usage
        else None
    )
    raw = {"id": body.get("id")}
    if message.get("tool_calls"):
        raw["tool_calls"] = message["tool_calls"]  # kept even when there is also text
    trace = find_trace(body, trace_path, target_name) or requested_tools(message, model)
    return TargetResponse(text=text, usage=token_usage, raw=raw, trace=trace)


class OpenAICompatibleSettings(TargetSettings):
    """Config block for type: openai_compatible."""

    base_url: str = "https://api.openai.com/v1"
    model: str
    api_key_env: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    metadata_keys: list[str] = Field(default_factory=list)  # case metadata to send along


def build_openai_compatible(
    name: str, raw: Mapping[str, Any], deps: TargetDeps
) -> OpenAICompatibleTarget:
    """TargetBuilder for OpenAI-compatible endpoints."""
    settings = parse_settings(OpenAICompatibleSettings, name, raw)
    return OpenAICompatibleTarget(
        name=name,
        client=deps.client,
        base_url=settings.base_url,
        model=settings.model,
        api_key=secret_from_env(deps.env, settings.api_key_env, f"target '{name}'"),
        params=settings.params,
        metadata_keys=settings.metadata_keys,
    )
