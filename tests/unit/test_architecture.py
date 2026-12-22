"""Dependency rule: domain imports only itself; application imports only domain."""

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parents[2] / "src" / "trellis_evals"
ALLOWED = {
    "domain": {"domain"},
    "application": {"domain", "application"},
}


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


@pytest.mark.parametrize("layer", ALLOWED)
def test_layer_imports_point_inward(layer: str) -> None:
    for path in (PACKAGE / layer).rglob("*.py"):
        for module in imported_modules(path):
            if module.startswith("trellis_evals."):
                assert module.split(".")[1] in ALLOWED[layer], f"{path.name} imports {module}"


def test_domain_has_no_io_dependencies() -> None:
    forbidden = {"httpx", "sqlite3", "jinja2", "yaml", "typer", "rich", "datasets", "os", "pathlib"}
    for path in (PACKAGE / "domain").rglob("*.py"):
        roots = {m.split(".")[0] for m in imported_modules(path)}
        assert not roots & forbidden, f"{path.name} imports {roots & forbidden}"
