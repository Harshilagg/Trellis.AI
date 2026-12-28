"""cross-check: Groq throttling/retry/cap, flags, resume, review export."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from pathlib import Path

import httpx
import pytest

from tests.data.test_verification import case
from trellis_cli.grading import EvalsCaseGrader
from trellis_core.domain.cases import GraderSpec, Message, TestCase
from trellis_core.domain.enums import Role
from trellis_core.guard.llm_models import LLM, LLMRole
from trellis_data.domain.errors import DailyCapReached, ModelCallError
from trellis_data.domain.models import DraftCase
from trellis_data.quality.adapters.crosscheck_store import JsonlCrossCheckStore
from trellis_data.quality.adapters.csv_review import CsvReviewSheet
from trellis_data.quality.adapters.groq_chat import GroqChat, parse_duration
from trellis_data.quality.cross_check import CrossCheck
from trellis_data.quality.crosscheck import Flag, GradeRecord, case_flags
from trellis_data.quality.export_review import ExportReview

SPEC = LLM(name="m", maker="x", provider="groq", model="org/m", roles=[LLMRole.CROSS_CHECK])
HI = [Message(role=Role.USER, content="hi")]


def ok(text: str = "fine", remaining: str = "50") -> httpx.Response:
    body = {"choices": [{"message": {"content": text}}]}
    return httpx.Response(200, json=body, headers={"x-ratelimit-remaining-requests": remaining})


def chat(responses: list[httpx.Response | Exception]) -> tuple[GroqChat, list[float]]:
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    model = GroqChat(
        SPEC, "https://x/v1", "k", httpx.MockTransport(handler), sleep, min_interval_s=0
    )
    return model, sleeps


def test_parse_duration() -> None:
    assert parse_duration("7.5") == 7.5
    assert parse_duration("14m24s") == 864
    assert parse_duration("862ms") == pytest.approx(0.862)
    assert parse_duration("1h2m3s") == 3723
    assert parse_duration(None) is None


def test_short_429_and_5xx_are_retried() -> None:
    model, sleeps = chat(
        [
            httpx.Response(429, headers={"retry-after": "3"}, json={"error": {"message": "TPM"}}),
            httpx.Response(503),
            httpx.ConnectError("boom"),
            ok("answer"),
        ]
    )
    assert asyncio.run(model.complete(HI)) == "answer"
    assert sleeps[0] == 3.5 and len(sleeps) == 3


def test_daily_cap_stops_the_model() -> None:
    message = {"error": {"message": "Rate limit reached ... requests per day (RPD)"}}
    model, _ = chat([httpx.Response(429, headers={"retry-after": "30"}, json=message)])
    with pytest.raises(DailyCapReached):
        asyncio.run(model.complete(HI))
    with pytest.raises(DailyCapReached):  # no further requests are sent
        asyncio.run(model.complete(HI))


def test_last_request_of_the_day_is_kept_then_capped() -> None:
    model, _ = chat([ok("last", remaining="0")])
    assert asyncio.run(model.complete(HI)) == "last"
    with pytest.raises(DailyCapReached):
        asyncio.run(model.complete(HI))


def test_bad_request_and_empty_reply_are_call_errors() -> None:
    model, _ = chat([httpx.Response(400, json={"error": {"code": "bad"}}), ok("  ")])
    with pytest.raises(ModelCallError, match="HTTP 400 bad"):
        asyncio.run(model.complete(HI))
    with pytest.raises(ModelCallError, match="empty"):
        asyncio.run(model.complete(HI))


def grade(*results: bool | None) -> GradeRecord:
    return GradeRecord(case_id="c", model="m", graders_hash="h", results=list(results))


def test_flags() -> None:
    code = GraderSpec(type="contains_any", params={"values": ["x"]})
    judge = GraderSpec(type="llm_judge", params={"rubric": "r"})
    assert case_flags([code], [grade(True)] * 3) == [Flag.TOO_EASY]
    assert case_flags([code, judge], [grade(False, True)] * 3) == [
        Flag.SUSPECT_KEY,
        Flag.JUDGE_DISAGREES,
    ]
    assert case_flags(
        [code, judge], [grade(False, False), grade(True, False), grade(True, True)]
    ) == [Flag.JUDGE_DISAGREES]
    mixed = [grade(False, False), grade(False, True), grade(False, False)]
    assert Flag.SUSPECT_KEY not in case_flags([code, judge], mixed)


class FakeModel:
    def __init__(self, name: str, replies: dict[str, str], cap_after: int | None = None) -> None:
        self.name, self._replies, self._cap_after, self.calls = name, replies, cap_after, 0

    async def complete(self, messages: Sequence[Message]) -> str:
        if self._cap_after is not None and self.calls >= self._cap_after:
            raise DailyCapReached(self.name)
        self.calls += 1
        return self._replies[messages[-1].content]


class Cases:
    def __init__(self, cases: list[DraftCase]) -> None:
        self._cases = cases

    def load(self, domain: str) -> list[DraftCase]:
        return self._cases

    def save(self, domain: str, cases: Sequence[DraftCase]) -> None:  # pragma: no cover
        raise NotImplementedError


class FakeJudge:
    """Code graders via evals; llm_judge passes iff the answer says 'good'."""

    def __init__(self) -> None:
        self._code = EvalsCaseGrader()
        self.calls = 0

    def grade(self, test_case: TestCase, answer: str, grader: GraderSpec) -> bool | None:
        if grader.type == "llm_judge":
            self.calls += 1
            return "good" in answer
        return self._code.grade(test_case, answer, grader)


def test_cross_check_resumes_after_cap_and_flags(tmp_path: Path) -> None:
    graders = [GraderSpec(type="contains_any", params={"values": ["5 days"]})]
    cases = [case(f"c-{i}", question=f"question {i}", graders=graders) for i in range(4)]
    replies = {f"question {i}": "back in 5 days" for i in range(4)}
    store = JsonlCrossCheckStore(tmp_path)
    capped = FakeModel("c", replies, cap_after=2)
    models = [FakeModel("a", replies), FakeModel("b", replies), capped]
    run = CrossCheck(Cases(cases), store, models, "judge", FakeJudge(), seed=1)

    first = run.execute("demo")
    assert first.capped == ["c"] and len(first.complete) == 2
    assert all(o.flags == [Flag.TOO_EASY] for o in first.complete)

    fresh = [FakeModel("a", replies), FakeModel("b", replies), FakeModel("c", replies)]
    second = CrossCheck(Cases(cases), store, fresh, "judge", FakeJudge(), seed=1).execute("demo")
    assert len(second.complete) == 4
    assert [m.calls for m in fresh] == [0, 0, 2]  # only the missing answers were requested

    sheet = CsvReviewSheet(tmp_path / "review.csv")
    path, rows = ExportReview(sheet, seed=1).execute(second.outcomes, second.models)
    assert rows == 4  # all flagged too_easy
    first_row = sheet.read()[0]
    assert first_row.flags == ["too_easy"] and first_row.my_decision == ""
    assert (
        Path(path)
        .read_text("utf-8-sig")
        .splitlines()[0]
        .startswith("case_id,topic,question,expected_answer,quote,answer_a,answer_b,answer_c,flags")
    )
