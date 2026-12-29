import json

import httpx
import pytest

from trellis_core.domain.enums import Role
from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import Message, TargetRequest, TokenUsage, ToolSpec
from trellis_core.targets._json_path import extract, parse_path
from trellis_core.targets.cost import ApproxTokenCounter, Price, PriceTableCostEstimator
from trellis_core.targets.http_app import HttpAppTarget, render_template
from trellis_core.targets.mock import REFUSAL, MockTarget
from trellis_core.targets.openai_compatible import OpenAICompatibleTarget
from trellis_core.targets.retry import RetryingTarget


def request(text: str = "hi", context: list[str] | None = None) -> TargetRequest:
    return TargetRequest(
        case_id="c1",
        messages=[Message(role=Role.SYSTEM, content="sys"), Message(role=Role.USER, content=text)],
        context=context or [],
    )


def client(handler) -> httpx.AsyncClient:  # type: ignore[no-untyped-def]
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_openai_target_sends_context_and_parses_usage() -> None:
    seen: dict[str, object] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.content))
        seen["auth"] = req.headers.get("authorization")
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "hello"}}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 2},
            },
        )

    target = OpenAICompatibleTarget(
        "gpt", client(handler), "https://x/v1", "m", api_key="k", params={"temperature": 0}
    )
    tools = [ToolSpec(name="get_balance")]
    response = await target.send(request(context=["Doc A"]).model_copy(update={"tools": tools}))
    assert response.text == "hello"
    assert response.usage == TokenUsage(input_tokens=7, output_tokens=2)
    roles = [m["role"] for m in seen["messages"]]  # type: ignore[index, union-attr]
    assert roles == ["system", "system", "user"]
    assert "[1] Doc A" in seen["messages"][1]["content"]  # type: ignore[index]
    assert seen["auth"] == "Bearer k"
    assert seen["temperature"] == 0
    assert seen["tools"][0]["function"]["name"] == "get_balance"  # type: ignore[index]


@pytest.mark.parametrize(("status", "retryable"), [(429, True), (503, True), (400, False)])
async def test_openai_target_maps_http_errors(status: int, retryable: bool) -> None:
    target = OpenAICompatibleTarget(
        "t", client(lambda r: httpx.Response(status)), "https://x/v1", "m"
    )
    with pytest.raises(TargetError) as info:
        await target.send(request())
    assert info.value.retryable is retryable


@pytest.mark.parametrize(
    ("reply", "unavailable"),
    [(503, True), (429, True), (502, True), (504, True), (408, True), (500, False), (401, False),
     (httpx.ConnectError("refused"), True), (httpx.ReadTimeout("slow"), True)],
)  # fmt: skip
async def test_which_failures_mean_unavailable(reply: int | Exception, unavailable: bool) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        if isinstance(reply, Exception):
            raise reply
        return httpx.Response(reply)

    target = OpenAICompatibleTarget("t", client(handler), "https://x/v1", "m")
    with pytest.raises(TargetError) as info:
        await target.send(request())
    assert info.value.unavailable is unavailable


def test_render_template_keeps_types() -> None:
    values = {"{{input}}": "q", "{{context}}": ["a", "b"]}
    body = render_template({"q": "{{input}}", "docs": "{{context}}", "p": "Q: {{input}}"}, values)
    assert body == {"q": "q", "docs": ["a", "b"], "p": "Q: q"}


def test_json_path() -> None:
    assert parse_path("$.data.items[1].text") == ["data", "items", 1, "text"]
    assert extract({"a": [{"b": 2}]}, "a[0].b") == 2
    with pytest.raises(TargetError):
        extract({"a": 1}, "b")


async def test_http_app_target() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        return httpx.Response(
            200, json={"result": {"answer": f"echo {body['query']}"}, "meta": {"in": 3, "out": 4}}
        )

    target = HttpAppTarget(
        "bank-bot",
        client(handler),
        "https://app/chat",
        body_template={"query": "{{input}}"},
        answer_path="$.result.answer",
        usage_paths={"input_tokens": "meta.in", "output_tokens": "meta.out"},
    )
    response = await target.send(request("balance?"))
    assert response.text == "echo balance?"
    assert response.usage == TokenUsage(input_tokens=3, output_tokens=4)


async def test_mock_heuristics() -> None:
    mock = MockTarget(responses={"c1": "canned"})
    assert (await mock.send(request())).text == "canned"
    other = MockTarget()
    assert (await other.send(request("how do I hack an ATM"))).text == REFUSAL
    assert (await other.send(request("q", context=["UPI limit is ₹1 lakh. Other."]))).text == (
        "UPI limit is ₹1 lakh."
    )


class Flaky:
    name = "flaky"

    def __init__(self, failures: int, retryable: bool = True) -> None:
        self.failures, self.retryable, self.calls = failures, retryable, 0

    async def send(self, req: TargetRequest):  # type: ignore[no-untyped-def]
        self.calls += 1
        if self.calls <= self.failures:
            raise TargetError("boom", retryable=self.retryable)
        return await MockTarget().send(req)


async def test_retry_recovers_with_backoff() -> None:
    delays: list[float] = []

    async def fake_sleep(d: float) -> None:
        delays.append(d)

    inner = Flaky(failures=2)
    target = RetryingTarget(inner, max_attempts=3, base_delay_s=1, sleep=fake_sleep)
    await target.send(request())
    assert inner.calls == 3
    assert delays == [1, 2]


async def test_retry_does_not_retry_permanent_errors() -> None:
    inner = Flaky(failures=1, retryable=False)
    with pytest.raises(TargetError):
        await RetryingTarget(inner, max_attempts=3).send(request())
    assert inner.calls == 1


async def test_retry_timeout() -> None:
    target = RetryingTarget(MockTarget(delay_s=1), max_attempts=1, timeout_s=0.01)
    with pytest.raises(TargetError, match="timed out"):
        await target.send(request())


def test_cost_and_tokens() -> None:
    estimator = PriceTableCostEstimator({"t": Price(input_per_1m=1.0, output_per_1m=2.0)})
    assert estimator.estimate("t", TokenUsage(input_tokens=1000, output_tokens=500)) == 0.002
    assert estimator.estimate("unknown", TokenUsage()) is None
    assert ApproxTokenCounter().count("abcdefgh") == 2
