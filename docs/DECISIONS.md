# Decisions log

Short record of choices made while building Trellis Evals, and why.

1. **Grader types are strings, not an Enum.** An Enum would need editing for every new
   grader (violates Open/Closed). The single source of truth for a grader's name is its
   line in `adapters/graders/__init__.py::BUILTIN_GRADERS`.
2. **No decorator-based registration.** Decorators need a module-level global registry;
   the brief forbids globals. `container.py` loads explicit lists into `Registry` instances.
3. **Errors count as failures in pass rates.** A system that times out has failed its user.
   They are also counted separately (`errors`) so infra noise is visible.
4. **Skipped = every grader on a case returned `passed=None`.** A case with one decided
   grader and one skipped grader is judged on the decided one only.
5. **Consistency** = mean, over cases with ≥2 decided repeats, of the share of repeats that
   agree with the majority verdict. 1.0 = perfectly stable; 0.5 = coin flip (for k=2).
6. **Cost per 1,000 requests** = mean cost of requests with a known price × 1000.
7. **Percentiles use nearest-rank**, which is simple and exact for small samples.
8. **Domain models split across `models.py` (cases/grades/results) and `reports.py`
   (runs/summaries/comparisons)** to keep files under ~250 lines.
9. **`TargetRequest` carries optional `tools` and `metadata`** so agent / tool-call testing
   can be added without changing the Target port.
10. **Compare flips use repeat 0 only**; pass-rate regressions use all repeats.
