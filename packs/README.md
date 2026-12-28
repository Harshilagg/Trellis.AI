# packs/

Test packs in JSONL, one `TestCase` per line (see `domain/models.py`). `general_v1.jsonl`
has 140 Indian BFSI cases, 20 per category. `smoke_v1.jsonl` is a 5-case quick check.
`imported/` holds samples from public datasets (`trellis import`); each case records its
source and license. `squad_v2_25.jsonl` is CC-BY-SA-4.0 (share-alike, marked
`share_alike` in each case): ship it only in a separate share-alike pack.
`quarantine/` holds packs whose licence is unresolved ("Check terms"); do not ship them. Check a pack with `trellis validate <pack>`.
