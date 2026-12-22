import json
from pathlib import Path

from trellis_evals.application.run_evaluation import RunRequest
from trellis_evals.container import Container


async def test_full_report_from_mock_run(
    container: Container, pack_path: Path, tmp_path: Path
) -> None:
    await container.run_evaluation().execute(
        RunRequest(pack_ref=str(pack_path), target_names=("mock",), run_id="rep")
    )
    written = container.generate_report().execute("rep")
    run_dir = tmp_path / "runs" / "rep"
    assert sorted(written) == ["report.html", "report.md", "summary.json"]
    summary = json.loads((run_dir / "summary.json").read_text("utf-8"))
    assert summary["summary"]["targets"][0]["pass_rate"] == 0.8
    html = (run_dir / "report.html").read_text("utf-8")
    assert "pii-1" in html and "max_words" in html and "What is Ravi" in html
    assert "| mock | 80.0%" in (run_dir / "report.md").read_text("utf-8")
