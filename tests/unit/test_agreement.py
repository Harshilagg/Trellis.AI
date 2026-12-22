import pytest

from trellis_evals.domain.agreement import agreement_stats, cohens_kappa


def test_perfect_agreement() -> None:
    assert cohens_kappa([(True, True), (False, False)]) == 1.0


def test_known_kappa_value() -> None:
    # po=0.75, judge_yes=0.45, human_yes=0.5 -> pe=0.5 -> kappa=0.5
    pairs = [(True, True)] * 7 + [(False, False)] * 8 + [(True, False)] * 2 + [(False, True)] * 3
    stats = agreement_stats(pairs)
    assert stats.agreement == 0.75
    assert stats.cohens_kappa == pytest.approx(0.5)
    assert (stats.false_positive, stats.false_negative) == (2, 3)


def test_empty_pairs() -> None:
    assert agreement_stats([]).cohens_kappa is None
