"""Dependency rules.

Packages:  trellis_cli -> {trellis_evals, trellis_data} -> trellis_core.
           trellis_evals and trellis_data never import each other; core imports neither.
Layers:    domain imports only itself (+ core); application imports only domain (+ core).
"""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).parents[2] / "src"
PACKAGES = ("trellis_core", "trellis_evals", "trellis_data", "trellis_cli")

# package -> Trellis packages it may import (besides itself)
PACKAGE_DEPS = {
    "trellis_core": set(),
    "trellis_evals": {"trellis_core"},
    "trellis_data": {"trellis_core"},
    "trellis_cli": {"trellis_core", "trellis_evals", "trellis_data"},
}
LAYERED = ("trellis_evals", "trellis_data")
LAYER_DEPS = {
    "domain": {"domain"},
    "application": {"domain", "application"},
}
IO_MODULES = {"httpx", "sqlite3", "jinja2", "yaml", "typer", "rich", "datasets", "os", "pathlib"}
IO_MODULES_DATA = IO_MODULES | {"pypdf", "zipfile", "huggingface_hub"}


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def python_files(*parts: str) -> list[Path]:
    return sorted(SRC.joinpath(*parts).rglob("*.py"))


@pytest.mark.parametrize("package", PACKAGES)
def test_package_dependencies(package: str) -> None:
    allowed = PACKAGE_DEPS[package] | {package}
    for path in python_files(package):
        for module in imported_modules(path):
            root = module.split(".")[0]
            if root in PACKAGES:
                assert root in allowed, f"{package}/{path.name} imports {module}"


@pytest.mark.parametrize("package", LAYERED)
@pytest.mark.parametrize("layer", LAYER_DEPS)
def test_layer_imports_point_inward(package: str, layer: str) -> None:
    for path in python_files(package, layer):
        for module in imported_modules(path):
            if module.startswith(f"{package}."):
                assert module.split(".")[1] in LAYER_DEPS[layer], f"{path.name} imports {module}"


@pytest.mark.parametrize(
    ("package", "forbidden"),
    [("trellis_evals", IO_MODULES), ("trellis_data", IO_MODULES_DATA)],
)
def test_domain_has_no_io_dependencies(package: str, forbidden: set[str]) -> None:
    for path in python_files(package, "domain"):
        roots = {m.split(".")[0] for m in imported_modules(path)}
        assert not roots & forbidden, f"{path.name} imports {roots & forbidden}"


def test_core_models_have_no_io_dependencies() -> None:
    for name in ("models.py", "enums.py", "errors.py"):
        roots = {m.split(".")[0] for m in imported_modules(SRC / "trellis_core" / name)}
        assert not roots & IO_MODULES, f"{name} imports {roots & IO_MODULES}"


def test_only_trellis_cli_wires_both_packages() -> None:
    for package in ("trellis_core", "trellis_evals", "trellis_data"):
        for path in python_files(package):
            roots = {m.split(".")[0] for m in imported_modules(path)}
            assert not {"trellis_evals", "trellis_data"} <= roots, path
