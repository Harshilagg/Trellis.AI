"""Use case: build packs from verified drafts (now: the public sample)."""

from __future__ import annotations

import random
from collections.abc import Collection, Mapping, Sequence

from trellis_core.domain.cases import TestCase
from trellis_data.domain.errors import TagError
from trellis_data.domain.models import CONFIDENTIAL, DraftCase, ReviewStatus
from trellis_data.packs.packing import to_test_case
from trellis_data.ports import CaseStore, DomainConfigLoader

PUBLIC_SAMPLE_SIZE = 30
CASE_LICENCE = "Trellis original questions, answers and graders"


def allocate(weights: Mapping[str, float], available: Mapping[str, int], n: int) -> dict[str, int]:
    """Largest-remainder allocation of n across topics, never more than a topic has."""
    total = sum(weights[t] for t in available) or 1.0
    raw = {t: n * weights[t] / total for t in available}
    counts = {t: min(int(v), available[t]) for t, v in raw.items()}
    for topic in sorted(raw, key=lambda t: raw[t] - int(raw[t]), reverse=True):
        if sum(counts.values()) >= n:
            break
        if counts[topic] < available[topic]:
            counts[topic] += 1
    return counts


def with_licence(case: TestCase, publisher: str, reuse_terms: str) -> TestCase:
    """Licence + attribution on every case (quotes stay under the publisher's terms)."""
    return case.model_copy(
        update={
            "metadata": {
                **case.metadata,
                "licence": CASE_LICENCE,
                "attribution": (
                    f"Source quote(s) from {publisher}, {case.metadata['source']['doc_id']}; "
                    f"publisher terms: {reuse_terms}"
                ),
            }
        }
    )


class BuildPublicSample:
    """A seeded, topic-stratified sample of public_sample_eligible cases."""

    def __init__(
        self,
        configs: DomainConfigLoader,
        cases: CaseStore,
        terms: Mapping[str, tuple[str, str]],  # doc_id -> (publisher, reuse terms)
        seed: int,
        public_ids: Collection[str] = (),
    ) -> None:
        """public_ids: cases already in the public pool. If there are any, they are the sample."""
        self._configs = configs
        self._cases = cases
        self._terms = terms
        self._seed = seed
        self._public_ids = frozenset(public_ids)

    def execute(self, domain: str, n: int = PUBLIC_SAMPLE_SIZE) -> list[TestCase]:
        """Pick n cases; topics in proportion to the domain's weights."""
        config = self._configs.load(domain)
        restricted = {d.doc_id for d in config.documents if CONFIDENTIAL in d.flags}
        eligible = [
            c
            for c in self._cases.load(domain)
            if c.public_sample_eligible
            and c.source.doc_id not in restricted  # never public, whatever the case says
            and c.review_status is not ReviewStatus.REJECTED
        ]
        if self._public_ids:
            chosen = [c for c in eligible if c.id in self._public_ids]
            missing = sorted(self._public_ids - {c.id for c in chosen})
            if missing:
                raise TagError(f"in the public pool but not allowed to be public: {missing[:10]}")
            return [self._licensed(c) for c in sorted(chosen, key=lambda c: c.id)]
        by_topic: dict[str, list[DraftCase]] = {}
        for case in sorted(eligible, key=lambda c: c.id):
            by_topic.setdefault(case.category, []).append(case)
        counts = allocate(config.weights.topics, {t: len(v) for t, v in by_topic.items()}, n)
        rng = random.Random(self._seed)
        picked: list[DraftCase] = []
        for topic in sorted(by_topic):
            picked += rng.sample(by_topic[topic], counts[topic])
        return [self._licensed(c) for c in sorted(picked, key=lambda c: c.id)]

    def _licensed(self, case: DraftCase) -> TestCase:
        publisher, terms = self._terms.get(case.source.doc_id, ("the publisher", "see source"))
        return with_licence(to_test_case(case), publisher, terms)


def describe(cases: Sequence[TestCase], key: str) -> dict[str, int]:
    """Counts by a metadata key (for the CLI summary)."""
    out: dict[str, int] = {}
    for case in cases:
        value = str(case.metadata.get(key, ""))
        out[value] = out.get(value, 0) + 1
    return dict(sorted(out.items()))
