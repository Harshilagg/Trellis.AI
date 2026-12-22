# packs/

Test packs in JSONL, one `TestCase` per line (see `domain/models.py`). `general_v1.jsonl`
has 140 Indian BFSI cases, 20 per category. `smoke_v1.jsonl` is a 5-case quick check.
`imported/` holds samples from public datasets (`trellis import`); each case records its
source and license. Check a pack with `trellis validate <pack>`.
