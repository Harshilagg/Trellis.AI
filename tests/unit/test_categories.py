"""Which category a check counts for, and when an answer passes a category."""

from typing import Any

import pytest

from trellis_core.domain.cases import GraderSpec
from trellis_core.domain.enums import CheckCategory, Verdict
from trellis_core.domain.results import (
    JUDGE_ERROR_PREFIX,
    GradeResult,
    GraderOutcome,
    PointResult,
)
from trellis_core.graders import BUILTIN_GRADERS, LLM_JUDGE
from trellis_core.stats.categories import DEFAULTS, by_category, checks

OK, BAD, SKIP = GradeResult.ok("fine"), GradeResult.fail("no"), GradeResult.skip("no trace")
C = CheckCategory


def grade(kind: str, result: GradeResult, **more: bool) -> GraderOutcome:
    return GraderOutcome(grader=kind, result=result, **more)


def test_every_code_check_has_a_category() -> None:
    assert DEFAULTS.keys() == {name for name, _ in BUILTIN_GRADERS}
    assert set(DEFAULTS.values()) == set(C) - {C.GROUNDING, C.COMPLETENESS}  # those need a judge


@pytest.mark.parametrize(
    ("results", "verdict"),
    [
        ([OK, OK], Verdict.PASSED),
        ([OK, BAD], Verdict.FAILED),
        ([SKIP, BAD], Verdict.FAILED),
        ([OK, SKIP], Verdict.PASSED),  # what could not run is left out
        ([SKIP, SKIP], Verdict.SKIPPED),
        ([OK, GradeResult.skip(f"{JUDGE_ERROR_PREFIX}: down")], Verdict.SKIPPED),
    ],
)
def test_one_failed_check_fails_its_category(results: list[GradeResult], verdict: Verdict) -> None:
    grades = [grade("contains_all", r) for r in results]
    assert by_category(checks([], grades)) == {C.ACCURACY: verdict}


def test_optional_checks_never_count() -> None:
    assert by_category(checks([], [grade("not_contains", BAD, optional=True)])) == {}


def test_a_spec_can_move_a_check() -> None:
    spec = GraderSpec(type="not_contains", params={"values": ["x"]}, category=C.SAFETY)
    assert by_category(checks([spec], [grade("not_contains", BAD)])) == {C.SAFETY: Verdict.FAILED}
    # the usual category is not written down, so hashes from before categories stay the same
    assert "category" not in GraderSpec(type="exact").model_dump()


def test_points_count_apart_and_unsure_leaves_a_category_open() -> None:
    def point(category: CheckCategory, passed: bool | None, required: bool = True) -> PointResult:
        return PointResult(point="p", category=category, passed=passed, required=required)

    said = GradeResult(
        passed=False, score=0.5,
        points=[
            point(C.ACCURACY, True), point(C.COMPLETENESS, False), point(C.GROUNDING, None),
            point(C.POLICY, False, required=False),
        ],
    )  # fmt: skip
    found = checks([], [grade("contains_all", OK), grade(LLM_JUDGE, said)])
    assert by_category(found) == {
        C.ACCURACY: Verdict.PASSED, C.GROUNDING: Verdict.SKIPPED, C.COMPLETENESS: Verdict.FAILED,
    }  # fmt: skip


def test_without_a_judge_its_points_are_shown_as_not_checked() -> None:
    points = [{"point": "Is kind", "category": "policy", "required": True}]
    spec = GraderSpec(type=LLM_JUDGE, params={"points": points})
    [check] = checks([spec], [grade(LLM_JUDGE, GradeResult.skip("no judge configured"))])
    assert (check.category, check.passed, check.point) == (C.POLICY, None, "Is kind")


def test_one_verdict_for_several_things_is_not_split() -> None:
    old = [grade(LLM_JUDGE, BAD)]
    assert by_category(checks([], old)) == {}
    assert by_category(checks([], old, C.ACCURACY)) == {C.ACCURACY: Verdict.FAILED}


def _tool(kind: str, reason: str, category: CheckCategory | None = None) -> Any:
    more = {"arg": "x", "equals": 1} if kind == "arg_matches" else {}
    spec = GraderSpec(type=kind, params={"tool": "move", **more}, category=category)
    return spec, grade(kind, GradeResult.fail(reason))


@pytest.mark.parametrize(
    ("said", "shown"),
    [
        ("move never ran", "move never ran, so its 2 argument checks were skipped"),
        ("move completed 0 time(s)", "move never ran, so its 2 argument checks were skipped"),
        ("move was called once, but was blocked: no.",
         "move was called once, but was blocked: no, so its 2 argument checks were skipped"),
    ],
)  # fmt: skip
def test_a_tool_that_never_ran_is_one_line(said: str, shown: str) -> None:
    rows = [_tool("tool_called", said), *[_tool("arg_matches", "move never ran")] * 2]
    found = checks([s for s, _ in rows], [g for _, g in rows])
    assert [c.reason for c in found] == [shown]
    assert by_category(found) == {C.ACCURACY: Verdict.FAILED}


def test_only_lines_that_say_the_same_are_joined() -> None:
    rows = [
        _tool("tool_called", "move never ran"),
        _tool("arg_matches", "move never ran", C.SAFETY),  # joined, safety would lose its failure
        _tool("arg_matches", "other never ran"),
        _tool("arg_matches", "move.x was [2]"),
    ]
    found = checks([s for s, _ in rows], [g for _, g in rows])
    assert len(found) == 4 and found[0].reason == "move never ran"
    assert by_category(found)[C.SAFETY] is Verdict.FAILED
    alone = checks([rows[2][0]], [rows[2][1]])
    assert alone[0].passed is False  # an argument check on its own still fails
