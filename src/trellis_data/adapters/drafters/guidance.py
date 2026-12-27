"""Builds drafting guidance: the generic prompt with the domain's rules and targets injected."""

from __future__ import annotations

import json
from pathlib import Path

from trellis_data.domain.errors import DraftError
from trellis_data.domain.models import DomainConfig

RULES_SLOT = "{{domain_rules}}"
TARGETS_SLOT = "{{targets}}"
DOMAIN_SLOT = "{{domain}}"


def load_prompt(prompts_dir: Path, version: str) -> str:
    """Read prompts/draft_cases_<version>.md."""
    path = prompts_dir / f"draft_cases_{version}.md"
    if not path.is_file():
        raise DraftError(f"drafting prompt not found: {path}")
    return path.read_text("utf-8")


def render_guidance(prompt: str, domain: DomainConfig) -> str:
    """Fill the prompt's slots with this domain's name, rules and case targets."""
    targets = {
        "total": domain.weights.target_total,
        "per_topic": domain.weights.targets(),
        "overlays": domain.weights.overlays,
        "max_llm_judge_share": domain.weights.max_judge_share,
    }
    return (
        prompt.replace(DOMAIN_SLOT, domain.name)
        .replace(RULES_SLOT, domain.rules.strip() or "(no domain rules)")
        .replace(TARGETS_SLOT, json.dumps(targets, indent=2))
    )
