# adapters/storage/

Persistence adapters. Packs are JSONL files (one case per line); run results are
appended to `runs/<run_id>/results.jsonl` as they finish so `--resume` can continue a
crashed run; judge verdicts are cached in SQLite by content hash; human labels for
calibration are read from CSV. Swap any of these for a database later without touching
the application layer.
