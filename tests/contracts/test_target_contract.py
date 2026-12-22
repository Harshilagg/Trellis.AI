"""Liskov contract: every Target returns TargetResponse on success and TargetError on failure."""

from collections.abc import Callable

import httpx
import pytest

from trellis_evals.adapters.targets.http_app import HttpAppTarget
from trellis_evals.adapters.targets.mock import MockTarget
from trellis_evals.adapters.targets.openai_compatible import OpenAICompatibleTarget
from trellis_evals.adapters.targets.retry import RetryingTarget
from trellis_evals.domain.enums import Role
from trellis_evals.domain.errors import TargetError
from trellis_evals.domain.models import Message, TargetRequest, TargetResponse
from trellis_evals.domain.ports import Target

OPENAI_OK = {"choices": [{"message": {"content": "ok"}}]}


def _client(status: int, body: object) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(status, json=body))
    )


def _openai(healthy: bool) -> Target:
    return OpenAICompatibleTarget(
        "oa", _client(200 if healthy else 500, OPENAI_OK), "https://x/v1", "m"
    )


def _http_app(healthy: bool) -> Target:
    return HttpAppTarget(
        "app",
        _client(200 if healthy else 400, {"a": "ok"}),
        "https://app",
        body_template={"q": "{{input}}"},
        answer_path="a",
    )


def _mock(healthy: bool) -> Target:
    return MockTarget(failing_case_ids=frozenset() if healthy else frozenset({"c1"}))


def _retrying(healthy: bool) -> Target:
    return RetryingTarget(_mock(healthy), max_attempts=2)


BUILDERS: dict[str, Callable[[bool], Target]] = {
    "openai_compatible": _openai,
    "http_app": _http_app,
    "mock": _mock,
    "retrying": _retrying,
}

REQUEST = TargetRequest(case_id="c1", messages=[Message(role=Role.USER, content="hello")])


@pytest.mark.parametrize("build", BUILDERS.values(), ids=BUILDERS.keys())
async def test_target_success_contract(build: Callable[[bool], Target]) -> None:
    target = build(True)
    assert isinstance(target, Target)
    assert isinstance(target.name, str) and target.name
    response = await target.send(REQUEST)
    assert isinstance(response, TargetResponse)
    assert isinstance(response.text, str)


@pytest.mark.parametrize("build", BUILDERS.values(), ids=BUILDERS.keys())
async def test_target_failure_contract(build: Callable[[bool], Target]) -> None:
    with pytest.raises(TargetError):
        await build(False).send(REQUEST)
