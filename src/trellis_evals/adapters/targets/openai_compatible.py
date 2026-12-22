"""Target for any OpenAI-compatible /chat/completions endpoint (OpenAI, vLLM, Ollama, LiteLLM)."""

from __future__ import annotations

import json
from typing import Any

import httpx

from trellis_evals.adapters.targets._http_errors import raise_for_status, transport_error
from trellis_evals.adapters.targets._messages import to_openai, with_context
from trellis_evals.domain.errors import TargetError
from trellis_evals.domain.models import TargetRequest, TargetResponse, TokenUsage, ToolSpec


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
    ) -> None:
        self._name = name
        self._client = client
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._model = model
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._params = params or {}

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
        return _parse_completion(response, self._name)


def _tool_to_openai(tool: ToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters or {"type": "object", "properties": {}},
        },
    }


def _parse_completion(response: httpx.Response, target_name: str) -> TargetResponse:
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
    return TargetResponse(text=text, usage=token_usage, raw={"id": body.get("id")})
