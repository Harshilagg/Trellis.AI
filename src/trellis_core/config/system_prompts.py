"""config/system_prompts.yaml: the run-level system prompt for each kind of pack."""

from __future__ import annotations

from fnmatch import fnmatch
from pathlib import Path

import yaml
from pydantic import Field, TypeAdapter, ValidationError

from trellis_core.domain.cases import Frozen
from trellis_core.domain.errors import ConfigError

SYSTEM_PROMPTS_PATH = Path("config/system_prompts.yaml")


class SystemPrompt(Frozen):
    """A prompt and the pack names (glob) it applies to."""

    packs: str = Field(min_length=1)
    text: str = Field(min_length=1)


def system_prompt_for(pack: Path, path: Path = SYSTEM_PROMPTS_PATH) -> str | None:
    """The prompt for this pack file, or None if none is configured."""
    if not path.is_file():
        return None
    try:
        raw = yaml.safe_load(path.read_text("utf-8")) or []
        prompts = TypeAdapter(list[SystemPrompt]).validate_python(raw)
    except (yaml.YAMLError, ValidationError) as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    name = pack.name.partition(":")[2].partition("@")[0] or pack.stem  # shared:<name>@<version>
    return next((p.text for p in prompts if fnmatch(name, p.packs)), None)
