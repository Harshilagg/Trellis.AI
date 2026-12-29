# packs/

**These files have no licence yet.** The Apache 2.0 licence of this repo covers its code, not the cases:
some quote RBI and other official texts, whose terms for reuse haven't been checked.

Test packs in JSONL, one `TestCase` per line (see `trellis_core/domain/cases.py`). `general_v1.jsonl`
has 140 Indian BFSI cases, 20 per category. `smoke_v1.jsonl` is a 5-case quick check.
`imported/` holds samples from public datasets (`trellis evals import`); each case records its
source and license. `squad_v2_25.jsonl` is CC-BY-SA-4.0 (share-alike, marked
`share_alike` in each case): ship it only in a separate share-alike pack.
Case packs other than these and the 30-case public sample never go in the repo. Check a pack with `trellis evals validate <pack>`.
