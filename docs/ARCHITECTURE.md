# Architecture

Trellis Evals sends test cases to an AI system, grades the answers, and reports the
results. The code is organised in layers ("ports and adapters"). Dependencies point
**inward only**, and `tests/unit/test_architecture.py` enforces that.

```mermaid
flowchart TD
    CLI["cli/<br/>typer commands"] --> CONT["container.py<br/>composition root"]
    CLI --> APP
    CONT --> APP
    CONT --> ADP
    CONT --> CFG["config.py · registry.py"]

    subgraph APP["application/  (use cases)"]
        direction LR
        RE[RunEvaluation] --- GR[GenerateReport] --- CR[CompareRuns]
        CJ[CalibrateJudge] --- ID[ImportDataset] --- VP[ValidatePack]
    end

    subgraph DOM["domain/  (pure: no I/O)"]
        direction LR
        M[models · reports] --- P[ports] --- S[scoring · comparison · agreement]
    end

    subgraph ADP["adapters/  (all I/O)"]
        direction LR
        T[targets] --- G[graders] --- J[judges] --- ST[storage] --- RP[reporting] --- IM[importers]
    end

    APP --> DOM
    ADP --> DOM
    ADP -. implement .-> P
```

## The layers

**`domain/`: what the business is about.** Immutable pydantic models (`TestCase`,
`GradeResult`, `CaseResult`, `RunSummary`…), the error types, and the **ports**: small
`Protocol` interfaces such as `Target`, `Grader`, `Judge`, `Cache`, `ResultStore` and
`Reporter`. Scoring, regression detection and Cohen's kappa are pure functions here.
Nothing in this layer touches files, the network or the clock, so all of it can be
unit-tested in milliseconds.

**`application/`: what the system does.** One class per use case: `RunEvaluation`,
`GenerateReport`, `CompareRuns`, `CalibrateJudge`, `ImportDataset` and `ValidatePack`.
Use cases receive ports through their constructors and orchestrate them; they never
import an adapter. `CaseExecutor` runs one (case, target, repeat). `CachingJudge`
wraps any `Judge` with any `Cache`.

**`adapters/`: how it talks to the world.** Concrete implementations of the ports:
HTTP targets (OpenAI-compatible, a client's own app, an offline mock), code graders,
the LLM judge, JSONL/SQLite/CSV storage, JSON/Markdown/HTML reporters and Hugging Face
importers. Each package has a `BUILTIN_*` list. Adding a capability means writing a new
module and adding one line to that list.

**`container.py`: where it is wired together.** The composition root is the only module
that names concrete classes. It reads `AppConfig`, builds adapters (wrapping targets in
`RetryingTarget`, and the judge in `CachingJudge`), and returns ready-to-use use cases.
If you want to know "what object actually runs here?", look in this one file.

**`cli/`: the front door.** Each Typer command parses its flags, asks the container for
a use case, calls it and prints the result with Rich. The CLI holds no business logic.

## Following one run

`trellis run --pack packs/general_v1.jsonl --target mock`

1. `cli/main.py` builds a `RunRequest` and a `Container` from `config.yaml` (or defaults).
2. `RunEvaluation` asks `ValidatePack` to load the pack and build every grader. Bad
   specs fail here, before any API call is made.
3. It writes `manifest.json` and plans every (target × case × repeat) not already done.
   With `--resume`, that means everything missing or errored.
4. Up to `concurrency` jobs run at once. For each one, `CaseExecutor` calls the target
   (`RetryingTarget` adds timeouts and exponential backoff), measures latency, takes token
   usage from the target or estimates it, prices it, runs the graders, and returns a
   `CaseResult`. Target failures become error results, never exceptions.
5. Each result is appended to `results.jsonl` and fsynced at once, so a crash loses at
   most one line.
6. `scoring.summarize_run` aggregates everything, and `GenerateReport` renders
   `summary.json`, `report.md` and `report.html` into the run directory.

## Key rules

- **Skipped is not failed.** A grader returns `passed=None` when it can't decide (for
  example, no judge is configured). Skipped results are excluded from pass rates.
- **Errors count as failures**, and are also shown separately.
- **Secrets come only from env vars.** Config files hold variable *names* (`api_key_env`).
- **The judge prompt is versioned** (`judges/prompts/judge_v1.txt`). Changing the wording
  means adding `judge_v2`, because the version is part of the judge cache key.

## Where to start reading

`domain/ports.py` → `application/run_evaluation.py` → `application/case_executor.py`
→ `container.py`. Then read one adapter of each kind.

## Extending (and the later Trellis products)

New graders, targets, reporters and importers plug in through their `BUILTIN_*` list
(see `ADDING_A_GRADER.md`, `ADDING_A_TARGET.md`). Later products are meant to reuse the
domain and ports: Trellis Data could add importers and pack writers, and Trellis Gym
could add multi-turn targets (`TargetRequest` already carries `tools` and `metadata`).
