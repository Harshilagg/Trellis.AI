"""How often are the AI checks right? Asks the free grader about answers with known verdicts.

    uv run python tools/grader_test.py                        # dry run: only counts, sends nothing
    uv run --env-file .env python tools/grader_test.py --run  # sends what fits in today's limit

Each answer is asked twice: with all checks in one request, as a run does, and with its own check
alone. Results are kept in ~/.trellis/grader-test, so running it again the next day goes on.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

import httpx
import yaml

from trellis_app.domain.estimates import days_needed
from trellis_core.config.settings import AppConfig, RunConfig, apply_models_file
from trellis_core.container import EngineContainer
from trellis_core.domain.cases import GraderSpec, TestCase
from trellis_core.domain.claims import ClaimCheck
from trellis_core.domain.enums import Category, Role
from trellis_core.domain.errors import DailyCapReached, RunAbort
from trellis_core.domain.results import GradeResult, Message
from trellis_core.domain.traces import Trace
from trellis_core.graders import JUDGED_CLAIMS
from trellis_core.graders.claims import JudgedClaimsGrader
from trellis_core.guard.llm_guard import (
    Budget,
    GuardedTransport,
    UsageLedger,
    append_run_log,
    load_models_file,
    provider_keys,
    verify_free,
)
from trellis_core.guard.llm_models import LLMRole
from trellis_core.judges.claims_judge import CLAIMS_VERSION

ROOT = Path(__file__).parents[1]
ANSWERS = ROOT / "tests" / "fixtures" / "grader_answers.yaml"
USAGE = ROOT / "data" / "cache" / "usage"
KEPT = Path.home() / ".trellis" / "grader-test" / f"{CLAIMS_VERSION}.jsonl"
MODES = ("together", "alone")
ANY_ROLE = "A polite helper of the company the user writes to."


def answers() -> list[dict[str, Any]]:
    """Every invented answer, with an id and the check it is about."""
    found = yaml.safe_load(ANSWERS.read_text("utf-8"))
    return [
        {**a, "check": c, "id": f"{c}-{n}"}
        for c, its in found.items()
        for n, a in enumerate(its, 1)
    ]


def grader_input(a: dict[str, Any]) -> tuple[TestCase, str, Trace | None, list[Message]]:
    """An answer as the engine would hand it to a grader."""
    roles = (Role.USER, Role.ASSISTANT)
    messages = [Message(role=roles[n % 2], content=text) for n, text in enumerate(a["talk"])]
    metadata = {"expected_answer": a["expected"]} if a.get("expected") else {}
    case = TestCase(
        id=a["id"], category=Category.GROUNDEDNESS, input=a["talk"][0], follow_ups=a["talk"][2::2],
        graders=[GraderSpec(type="no_pii")], metadata=metadata,
    )  # fmt: skip
    steps = [{"status": "executed", **s} for s in a.get("steps", [])]
    data = {"tool_calls": steps} if steps else {}
    data |= {"retrieved": a["passages"]} if a.get("passages") else {}
    return case, a["talk"][-1], Trace.model_validate(data) if data else None, messages


def asked(a: dict[str, Any], mode: str) -> dict[str, Any]:
    """The settings of the grader. Together: every check this answer has something for."""
    params: dict[str, Any] = {"check": a["check"], "role": a.get("role", ANY_ROLE)}
    if mode == "together":
        out = set() if a.get("expected") else {ClaimCheck.ENOUGH}
        out |= set() if len(a["talk"]) > 2 else {ClaimCheck.MEMORY}
        params["together"] = [c.value for c in ClaimCheck if c not in out]
    return params


async def ask(grader: JudgedClaimsGrader, a: dict[str, Any]) -> GradeResult:
    """One answer, graded."""
    return await grader.grade_conversation(*grader_input(a))


def kept() -> dict[tuple[str, str], dict[str, Any]]:
    """Results of earlier days."""
    lines = KEPT.read_text("utf-8").splitlines() if KEPT.exists() else []
    return {(r["id"], r["mode"]): r for r in map(json.loads, lines)}


def table(results: list[dict[str, Any]]) -> str:
    """Per check and way of asking: right, and the three ways to be wrong."""
    lines = [
        f"{'check':10}{'asked':10}{'right':>7}{'wrong pass':>12}{'wrong fail':>12}"
        f"{'not checked':>13}"
    ]
    for check in ClaimCheck:
        for mode in MODES:
            its = [r for r in results if (r["check"], r["mode"]) == (check, mode)]
            n = Counter("open" if r["passed"] is None else "right" if r["passed"] is r["good"]
                        else "pass" if r["passed"] else "fail" for r in its)  # fmt: skip
            lines.append(f"{check:10}{mode:10}{n['right']:>3} / {len(its):<2}"
                         f"{n['pass']:>11}{n['fail']:>12}{n['open']:>13}")  # fmt: skip
    return "\n".join(lines)


async def main(run: bool) -> None:
    """Count what is missing, and ask it if told to."""
    models = load_models_file(ROOT / "config" / "models.yaml")
    [llm] = models.by_role(LLMRole.CLIENT_JUDGE)
    budget = Budget(models, UsageLedger(USAGE / "requests.jsonl"), "grader-test")
    done = kept()
    # an answer's two ways one after the other, so that a stopped test still compares both
    todo = [(a, m) for n in range(10) for a in answers() if a["id"].endswith(f"-{n + 1}")
            for m in MODES if (a["id"], m) not in done]  # fmt: skip
    left, cap = budget.remaining(llm).left or 0, models.cap_for(llm) or 1
    each = Counter(m for _, m in todo)
    print(f"{llm.name} at {llm.provider} ({llm.model}), prompt {CLAIMS_VERSION}")
    print(
        f"{len(todo)} requests to go: {each['together']} with all checks together, "
        f"{each['alone']} with one check alone. An invalid reply is asked for once more."
    )
    print(
        f"Left today: {left} of {cap}. That takes about {days_needed(len(todo), left, cap)} day(s)."
    )
    if not run:
        print("Dry run: nothing was sent. Add --run to send.")
        return
    verified = await verify_free(models, [llm], os.environ)
    guard = GuardedTransport(budget, verified, keys=provider_keys(models, os.environ))
    config = apply_models_file(AppConfig(), models, llm)
    config = config.model_copy(update={"run": RunConfig(cache_path=Path(":memory:"))})
    KEPT.parent.mkdir(parents=True, exist_ok=True)
    try:
        async with EngineContainer(config, transport=guard) as engine:
            for a, mode in todo:
                spec = GraderSpec(type=JUDGED_CLAIMS, params=asked(a, mode))
                grader = engine.build_grader(spec)
                assert isinstance(grader, JudgedClaimsGrader)
                result = await ask(grader, a)
                if "model call failed" in result.reason:
                    print(f"{a['id']:12}{mode:10} no reply, asked again next time")
                    continue
                row = {"id": a["id"], "mode": mode, "check": a["check"], "good": a["good"],
                       **result.model_dump(mode="json")}  # fmt: skip
                with KEPT.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(row, ensure_ascii=False) + "\n")
                should = "pass" if a["good"] else "fail"
                print(f"{a['id']:12}{mode:10} should {should}: {result.reason}")
    except (DailyCapReached, RunAbort, httpx.HTTPError) as exc:
        print(f"Stopped: {exc}. Run it again later to go on.")
    finally:
        append_run_log(USAGE / "runs.jsonl", budget)
    print(table(list(kept().values())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--run", action="store_true", help="send the requests")
    asyncio.run(main(parser.parse_args().run))
