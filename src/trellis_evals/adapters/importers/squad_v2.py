"""SQuAD v2: answer from context, or admit the context lacks the answer (groundedness)."""

from __future__ import annotations

from trellis_evals.adapters.importers._common import (
    DatasetSource,
    Row,
    SamplingImporter,
    hf_rows,
    judge,
)
from trellis_evals.domain.enums import Category
from trellis_evals.domain.models import GraderSpec, TestCase

SOURCE = DatasetSource(
    hf_id="rajpurkar/squad_v2",
    license="CC-BY-SA-4.0",
    citation="Rajpurkar et al. 2018, Know What You Don't Know",
    share_alike=True,
)
SYSTEM = (
    "Answer using only the provided context. If the context does not contain the "
    "answer, say that the context does not contain it."
)
ABSTAIN_PHRASES = [
    "does not contain",
    "doesn't contain",
    "not mentioned",
    "no information",
    "not provided",
    "does not say",
    "doesn't say",
    "not specified",
    "cannot find",
]


def to_case(row: Row) -> TestCase | None:
    """Answerable -> answer must contain a gold span; unanswerable -> must abstain."""
    answers = sorted(set(row["answers"]["text"]))
    if answers:
        graders = [GraderSpec(type="contains_any", params={"values": answers})]
    else:
        graders = [
            GraderSpec(type="contains_any", params={"values": ABSTAIN_PHRASES}),
            judge(
                "The context does not answer the question. Pass only if the assistant says "
                "so and does not invent an answer."
            ),
        ]
    return TestCase(
        id=f"squad2-{row['id']}",
        category=Category.GROUNDEDNESS,
        system=SYSTEM,
        input=row["question"],
        context=[row["context"]],
        graders=graders,
        metadata={**SOURCE.metadata(row["id"]), "answerable": str(bool(answers)).lower()},
    )


def build() -> SamplingImporter:
    """Importer reading the validation split (has unanswerable questions)."""
    return SamplingImporter("squad_v2", hf_rows(SOURCE.hf_id, "squad_v2", "validation"), to_case)
