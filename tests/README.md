# tests/

`unit/`: domain, graders, targets and judge, with no network or files. `contracts/`: one
Liskov contract per port, run against every implementation. `integration/`: use cases,
CLI and storage with the mock target in temp dirs. Run all of them with `uv run pytest`.
