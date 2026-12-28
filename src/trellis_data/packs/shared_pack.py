"""Shared packs: a fixed list of case versions, so an old score can always be reproduced."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import date

from pydantic import Field

from trellis_core.domain.cases import Frozen, TestPack
from trellis_data.domain.errors import StorageError
from trellis_data.domain.tags import StoredCase, not_scorable
from trellis_data.packs.packing import to_test_case

SCHEME = "shared"
NAME = re.compile(r"[a-z0-9_]+")
_REF = re.compile(r"(?:shared:)?([a-z0-9_]+)@([1-9][0-9]*)")


class PackEntry(Frozen):
    """One case, pinned to one version of its content."""

    id: str
    content_hash: str


class PackManifest(Frozen):
    """Version `version` of pack `name`. Never changed once saved."""

    name: str = Field(pattern=r"^[a-z0-9_]+$")
    version: int = Field(ge=1)
    created_on: date
    cases: list[PackEntry] = Field(min_length=1)


def parse_ref(ref: str) -> tuple[str, int]:
    """'shared:name@2' -> ('name', 2). The version is required, so a resumed run can't drift."""
    match = _REF.fullmatch(ref)
    if match is None:
        raise StorageError(f"{ref!r}: write a shared pack as shared:<name>@<version>")
    return match[1], int(match[2])


def new_version(name: str, version: int, today: date, cases: Sequence[StoredCase]) -> PackManifest:
    """A manifest of these cases; those that must not be scored are left out."""
    chosen = [c for c in cases if not_scorable(c.tags) is None]
    if not chosen:
        raise StorageError("no scorable cases match")
    entries = [PackEntry(id=c.id, content_hash=c.content_hash) for c in chosen]
    return PackManifest(name=name, version=version, created_on=today, cases=entries)


def to_pack(
    manifest: PackManifest, versions: Mapping[str, StoredCase], now: Mapping[str, StoredCase]
) -> TestPack:
    """The runnable pack. Refused if a case has since become unscorable (e.g. put on sale)."""
    problems = []
    for entry in manifest.cases:
        current = now.get(entry.id)
        why = "it is no longer stored" if current is None else not_scorable(current.tags)
        if why:
            problems.append(f"{entry.id}: {why}")
    if problems:
        raise StorageError(f"{manifest.name}@{manifest.version} can't be run: {problems[:10]}")
    return TestPack(
        name=manifest.name, cases=[to_test_case(versions[e.id].case) for e in manifest.cases]
    )
