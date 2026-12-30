"""Puts what an AI grader could say into the newest run: the browser tests ask no real one."""

from pathlib import Path

from trellis_app.adapters.secrets import MemorySecrets
from trellis_app.container import AppContainer
from trellis_core.config.runtime import RuntimeSettings
from trellis_core.domain.results import ClaimResult, GradeResult

SAID = {
    "respectful": [
        ClaimResult(claim="The reply is polite.", passed=True, evidence="You asked",
                    source="Reply 1"),
    ],
    "backed_by_passages": [
        ClaimResult(claim="Refunds take 5 days.", passed=True, evidence="Refunds take 5 days",
                    source="Passage 1"),
        ClaimResult(claim="Refunds are always free.", passed=False, evidence="You asked",
                    source="Reply 1"),
        ClaimResult(claim="Refunds go to the card.", passed=None, evidence="to your card",
                    note="the grader said yes, but its quote is not in the texts"),
    ],
}  # fmt: skip
WHY = {
    "respectful": "the only claim holds, with a quote",
    "backed_by_passages": "not backed by what the system found: Refunds are always free",
}


def main() -> None:
    """Change the grades of the checks above, and nothing else."""
    import os

    home = RuntimeSettings.from_env(os.environ).home
    app = AppContainer(Path.cwd(), home, lambda: None, MemorySecrets())  # type: ignore[arg-type,return-value]
    workspace = app.accounts.default().workspace_id
    run = app.store.runs(workspace)[0].id
    for result in app.store.results(workspace, run):
        grades = [
            g.model_copy(
                update={
                    "result": GradeResult(
                        passed=all(c.passed for c in SAID[g.check]),
                        score=0,
                        reason=WHY[g.check],
                        claims=SAID[g.check],
                    )
                }
            )
            if g.check in SAID
            else g
            for g in result.grades
        ]
        app.store.save_result(workspace, run, result.model_copy(update={"grades": grades}))


main()
