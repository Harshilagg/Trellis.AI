"""Pure judge-vs-human agreement metrics (percent agreement and Cohen's kappa)."""

from __future__ import annotations

from collections.abc import Sequence

from trellis_evals.domain.reports import AgreementStats


def cohens_kappa(pairs: Sequence[tuple[bool, bool]]) -> float | None:
    """Cohen's kappa for binary (judge, human) pairs; None if there are no pairs."""
    n = len(pairs)
    if n == 0:
        return None
    observed = sum(judge == human for judge, human in pairs) / n
    judge_yes = sum(judge for judge, _ in pairs) / n
    human_yes = sum(human for _, human in pairs) / n
    expected = judge_yes * human_yes + (1 - judge_yes) * (1 - human_yes)
    if expected == 1.0:
        return 1.0 if observed == 1.0 else 0.0
    return (observed - expected) / (1 - expected)


def agreement_stats(pairs: Sequence[tuple[bool, bool]], unmatched: int = 0) -> AgreementStats:
    """Summarize agreement between judge verdicts and human labels."""
    n = len(pairs)
    return AgreementStats(
        n=n,
        agreement=(sum(j == h for j, h in pairs) / n) if n else None,
        cohens_kappa=cohens_kappa(pairs),
        true_positive=sum(j and h for j, h in pairs),
        true_negative=sum(not j and not h for j, h in pairs),
        false_positive=sum(j and not h for j, h in pairs),
        false_negative=sum(not j and h for j, h in pairs),
        unmatched_labels=unmatched,
    )
