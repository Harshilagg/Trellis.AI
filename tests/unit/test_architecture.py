"""Dependency rules (see docs/architecture.md).

Packages:  trellis_cli -> products -> trellis_core. Products never import each other.
           trellis_worker runs trellis_app's jobs; trellis_api puts an API over trellis_app and
           reads Trellis cases from trellis_data. So client data and Trellis data never meet in
           a product: trellis_app and trellis_data can't import each other.
Purity:    in core, `domain`, `ports` and `stats` do no I/O; in products, I/O lives only in
           `adapters/`, `storage/`, `config/`, `cli.py` / `cli/` and `container.py`.
"""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).parents[2] / "src"
CORE = "trellis_core"
CLI = "trellis_cli"
PACKAGES = sorted(p.name for p in SRC.iterdir() if (p / "__init__.py").is_file())
OUTER = {  # packages that join products, and what each may import besides itself and core
    CLI: set(PACKAGES),
    "trellis_api": {"trellis_app", "trellis_data"},
    "trellis_worker": {"trellis_app"},
}
PRODUCTS = [p for p in PACKAGES if p != CORE and p not in OUTER]

IO_MODULES = {
    "httpx", "sqlite3", "jinja2", "yaml", "typer", "rich", "datasets", "os", "pathlib", "pypdf",
    "zipfile", "huggingface_hub", "subprocess", "socket", "google", "starlette",
    "uvicorn", "fastapi", "keyring",
}  # fmt: skip
PURE_CORE = ("domain", "ports", "stats")
IO_FOLDERS = {"adapters", "storage", "config", "cli"}
IO_FILES = {"cli.py", "container.py"}

# engine code may use core's inner layers only, never a concrete adapter
ENGINE_MAY_IMPORT = {"domain", "ports", "stats", "engine"}


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def python_files(*parts: str) -> list[Path]:
    files = sorted(SRC.joinpath(*parts).rglob("*.py"))
    assert files, f"no files under {parts}: the rule would pass without checking anything"
    return files


def io_violations(path: Path) -> set[str]:
    return {m.split(".")[0] for m in imported_modules(path)} & IO_MODULES


@pytest.mark.parametrize("package", PACKAGES)
def test_package_dependencies(package: str) -> None:
    allowed = {package, CORE} | OUTER.get(package, set())
    if package == CORE:
        allowed = {CORE}
    for path in python_files(package):
        for module in imported_modules(path):
            root = module.split(".")[0]
            if root in PACKAGES:
                assert root in allowed, f"{path.relative_to(SRC)} imports {module}"


@pytest.mark.parametrize("layer", PURE_CORE)
def test_core_inner_layers_are_pure(layer: str) -> None:
    for path in python_files(CORE, layer):
        assert not io_violations(path), f"{path.relative_to(SRC)}: {io_violations(path)}"
        for module in imported_modules(path):
            if module.startswith(f"{CORE}."):
                # ports/evaluation.py re-uses the pure model-config types in guard.llm_models
                assert module.split(".")[1] in PURE_CORE, f"{path.name} imports {module}"


def test_engine_depends_on_ports_not_adapters() -> None:
    for path in python_files(CORE, "engine"):
        assert not io_violations(path), f"{path.name}: {io_violations(path)}"
        for module in imported_modules(path):
            if module.startswith(f"{CORE}."):
                assert module.split(".")[1] in ENGINE_MAY_IMPORT, f"{path.name} imports {module}"


@pytest.mark.parametrize("package", [p for p in PRODUCTS if p != "trellis_evals"])
def test_product_io_stays_in_adapters(package: str) -> None:
    for path in python_files(package):
        inner = path.relative_to(SRC / package)
        if set(inner.parts[:-1]) & IO_FOLDERS or inner.name in IO_FILES:
            continue
        assert not io_violations(path), f"{path.relative_to(SRC)}: {io_violations(path)}"


def test_client_data_and_trellis_data_are_separate_products() -> None:
    assert {"trellis_app", "trellis_data"} <= set(PRODUCTS)


def test_route_handlers_hold_no_logic() -> None:
    """Routes call services: they never reach the store, the engine or files themselves."""
    refused = (
        "trellis_app.storage", "trellis_app.adapters", "trellis_app.ports",
        "trellis_core.engine", "trellis_data", "sqlite3",
    )  # fmt: skip
    for path in python_files("trellis_api", "routes"):
        for module in imported_modules(path):
            assert not module.startswith(refused), f"{path.name}: {module}"
