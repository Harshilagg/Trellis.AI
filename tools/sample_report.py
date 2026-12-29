"""Make the website's sample report from a real run of a demo system.

Usage: uv run python tools/sample_report.py RUN_ID

Works on a temporary copy of the client store, so nothing is written to it. Refuses to write the
report if it holds a key, a path of this computer, an internal id or real-looking personal data.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

from trellis_api.library import SampleLibrary
from trellis_app.adapters.secrets import MemorySecrets
from trellis_app.container import AppContainer, _kinds_of_pii
from trellis_app.domain.models import Context
from trellis_app.domain.redaction import clean_text

ROOT = Path(__file__).parents[1]
FRONTEND = ROOT / "frontend"
STORE = Path.home() / ".trellis" / "app"
# The demo airline is made up, but this name belongs to a real one.
RENAMED = (("SkyMiles", "Skylark Miles"), ("skymiles", "skylark miles"))
UNWANTED = {
    "a path": re.compile(r"/Users/|/home/|/private/|[A-Z]:\\\\"),
    "a local address": re.compile(r"localhost|127\.0\.0\.1"),
    "an internal id": re.compile(r"\b(org|ws|tgt|pack|job|rep)_[0-9a-f]{12}\b"),
    "an unchanged name": re.compile("skymiles", re.IGNORECASE),
}


def renamed(text: str) -> str:
    """With the made-up names."""
    for old, new in RENAMED:
        text = text.replace(old, new)
    return text


def check(text: str) -> None:
    """Stop if something in the report must not be public."""
    found = [what for what, pattern in UNWANTED.items() if pattern.search(text)]
    if clean_text(text) != text:
        found.append("something shaped like a key")
    found += _kinds_of_pii(re.sub(r"<style>.*?</style>", "", text, flags=re.DOTALL))
    if found:
        sys.exit(f"not written: the report holds {', '.join(found)}")


def main(run_id: str) -> None:
    """Write the page's data and the downloadable report."""
    with tempfile.TemporaryDirectory() as folder:
        shutil.copytree(STORE, Path(folder) / "app")
        app = AppContainer(
            ROOT, Path(folder), lambda: SampleLibrary(ROOT / "packs"), MemorySecrets()
        )
        workspace = next(
            o for o in app.store.workspaces() if any(r.id == run_id for r in app.store.runs(o.id))
        )
        ctx = Context(workspace_id=workspace.id, user_id="", actor="sample report")
        report = app.results.export(ctx, run_id, "html")
        html = renamed(app.results.download(ctx, report.id)[1])
        run = app.runs.get(ctx, run_id).run
        summary = app.results.summary(ctx, run_id)
        cases = app.results.cases(ctx, run_id)
    data = {
        "system": run.subjects[0],
        "release": run.spec.release_label,
        "date": run.created_at.date().isoformat(),
        "grader": run.judge,
        "score": summary.subjects[0].overall.model_dump(mode="json"),
        "cases": [c.model_dump(mode="json", exclude={"subject", "repeat"}) for c in cases],
    }
    text = renamed(json.dumps(data, ensure_ascii=False, indent=1)) + "\n"
    check(html)
    check(text)
    (FRONTEND / "content").mkdir(exist_ok=True)
    (FRONTEND / "content" / "sample-report.json").write_text(text, encoding="utf-8")
    (FRONTEND / "public" / "sample-report.html").write_text(html, encoding="utf-8")
    print(f"written: {len(cases)} cases")


if __name__ == "__main__":
    main(sys.argv[1])
