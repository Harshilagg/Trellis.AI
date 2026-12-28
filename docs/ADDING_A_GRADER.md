# Adding a grader

A grader answers one question about one answer: does it pass this check? Adding one
takes **one new file, one registration line and tests**. No existing class changes.

## 1. Write the grader: `src/trellis_core/graders/<name>.py`

```python
class StartsWithParams(GraderParams):          # strict pydantic model for the params
    """The required prefix and whether case matters."""
    prefix: str = Field(min_length=1)
    case_sensitive: bool = False


class StartsWithGrader:
    """Passes when the answer starts with the prefix."""

    def __init__(self, params: StartsWithParams) -> None:
        self._params = params

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> StartsWithGrader:
        """Build from a pack's grader spec (bad params -> PackValidationError)."""
        return cls(parse_params(StartsWithParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Return GradeResult.ok(...) / .fail(...) / .skip(...); never raise for bad answers."""
        ...
```

Rules:
- Validate params in `from_spec`, so mistakes surface in `trellis evals validate`, not mid-run.
- `score` is 0–1. Give partial credit where it makes sense (see `ContainsAllGrader`).
- Return `GradeResult.skip(reason)` when the grader can't decide; skipped results don't
  count toward pass rates.
- Never put full PII in `reason` (use `pii.mask`).

To check what an agent *did* rather than what it said, write a trace grader: add
`grade_trace(case, answer, trace)`, and let `grade` return a skip, because without a trace there is
nothing to decide on. See `trellis_core/graders/trace.py`.

## 2. Register it: one line in `trellis_core/graders/__init__.py`

```python
    ("starts_with", StartsWithGrader.from_spec),
```

The string is the name pack authors use: `{"type": "starts_with", "params": {"prefix": "Namaste"}}`.

## 3. Test it

- Add `"starts_with": {"prefix": "ok"}` to `SAMPLE_PARAMS` in
  `tests/contracts/test_grader_contract.py`. The contract test then checks your grader
  against the `Grader` port with awkward inputs (empty, huge, binary-ish). The test
  fails if you forget this step.
- Add `tests/unit/test_<name>_grader.py` with pass, fail and bad-params cases.

The complete change for `starts_with` is one commit. See it with
`git log --grep starts_with -p`. It touches 4 files with 62 lines added and none changed.

Graders that need a dependency (like `llm_judge`, which needs a `Judge`) are registered
in `container.py` through a small factory function instead of the list.
