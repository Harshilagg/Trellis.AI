# Architecture

Trellis is one repo with separate products on a shared core. Data, Evals and Security can be used
or sold together or apart, because **a product never imports another product**.

```mermaid
flowchart TD
    CLI["trellis_cli<br/>the trellis command"] --> DATA & EVALS & SEC & AG
    DATA["trellis_data<br/>sources to verified cases"] --> CORE
    EVALS["trellis_evals<br/>leaderboards, comparisons"] --> CORE
    SEC["trellis_security<br/>(phase 4)"] -.-> CORE
    AG["trellis_agents<br/>demo clients (phase 3)"] -.-> CORE
    CORE["trellis_core<br/>shared engine"]
```

## The dependency rules

`tests/unit/test_architecture.py` fails the build if one is broken.

1. `trellis_cli` may import every package. Products import only `trellis_core`. Core imports none
   of them.
2. In core, `domain`, `ports` and `stats` do no I/O and import only each other.
3. In core, `engine` works through ports. It never imports a concrete grader, target or store.
4. In products, files and network are touched only in `adapters/`, `storage/`, `config/`, `cli.py`
   and `container.py`.

If one product needs something from another, `trellis_cli` passes it in. Example: the cross-check in
`trellis_data` needs graders, so `trellis_cli/grading.py` hands them over through the `CaseGrader`
port.

## trellis_core

| Folder | Holds |
|---|---|
| `domain/` | immutable models (`cases`, `results`, `reports`), enums, errors, hashes |
| `ports/` | interfaces: `Target`, `Grader`, `Judge`, `ResultStore`, `Reporter`, `Clock`… |
| `stats/` | pass rates, comparison, judge agreement |
| `engine/` | use cases: run with repeats and resume, report, compare, calibrate, validate |
| `graders/`, `judges/`, `targets/`, `reporting/`, `storage/`, `system/` | adapters for the ports |
| `guard/` | free-only cost guard: verified models, daily caps per key, pacing, usage log |
| `config/` | `config.yaml`, settings from the environment, redacted logging |
| `cli/` | error handling and tables shared by every command group |
| `container.py` | `EngineContainer`: wires the engine. Products subclass it |

## trellis_data

| Folder | Holds |
|---|---|
| `sources/` | source registry, licence gate, document ingest, public dataset import |
| `drafting/` | case drafters and draft checks |
| `quality/` | verification, cross-check, review sheet export and import |
| `packs/` | pack building |
| `taxonomy/` | one YAML file per sector: subsectors and tasks |
| `sync/` | push to Firestore, and the catalogue of cases and gaps |
| `storage/`, `config/` | case stores (files, Firestore), domain and model configuration |
| `domain/`, `ports.py` | models and interfaces shared by the folders above |

## Where cases are stored

| Data | Where |
|---|---|
| Trellis' own cases, taxonomy and source details | Firestore, region `nam5` (United States) |
| Source documents (PDFs, extracted text) | local only; never in Firestore |
| Client data, when we have it | **a separate Firebase project in `asia-south1` (Mumbai)** |

**Client data never goes into the `nam5` project.** A Firestore region can't be changed later, so
the separate project has to exist before the first client record arrives.

```
cases/{sector}                                        summary: counts by pool, review status, origin
cases/{sector}/{subsector}/{task}                     the same, plus the task's status
cases/{sector}/{subsector}/{task}/items/{case_id}     one case
  .../items/{case_id}/revisions/{content_hash}        its older versions
taxonomy/{sector}   sources/{source_id}   usage/{date}
```

- Folder names come only from the taxonomy; the store refuses anything else.
- All cases are listed with a collection group query on `items`. A case id exists once across all
  sectors.
- Moving a case to another task creates it there, copies its revisions and deletes the old
  documents in one batch.

**Restricted means never public and never sold.** A case from a confidential source has
`tags.restricted: true`. It is stored with the others, but code refuses to put it in the `public` or
`for_sale` pool or in a public sample, and limits its quotes to a short excerpt. The source document
and its details stay off Firestore.

`config/firestore.yaml` names the expected region and the daily caps. `trellis data push` checks
the region, the edition and the access rules each time. It refuses to write unless the rules are
confirmed to deny everyone but the service account (`firebase/firestore.rules`).

## Following one run

`trellis evals run --pack packs/general_v1.jsonl --target mock`

1. The CLI builds a `RunRequest` and a `Container`.
2. `RunEvaluation` loads the pack and builds every grader, so a bad spec fails before any call.
3. It writes the manifest and plans every (target × case × repeat) not done yet.
4. `CaseExecutor` calls the target, measures it, runs the graders and returns a `CaseResult`. Target
   failures become error results.
5. Each result is saved at once, so a crash loses at most one line and `--resume` continues.
6. `scoring` summarises, and the reporters write `summary.json`, `report.md` and `report.html`.

With `--models config/models.yaml`, every request also passes through the cost guard, which refuses
unverified models, counts each request against its own key's daily cap, and stops on any billing
message.

## Key rules

- **Skipped is not failed.** A grader that can't decide returns `passed=None` and is left out of
  pass rates. Errors do count as failures, and are shown separately.
- **Secrets come only from environment variables.** Config files hold variable names.
- **Judge prompts are versioned.** New wording means a new version, because it is part of the cache
  key.

## Adding things

| To add | Do this |
|---|---|
| a grader | one file in `trellis_core/graders/`, one line in `BUILTIN_GRADERS` ([guide](ADDING_A_GRADER.md)) |
| a target type | one file in `trellis_core/targets/`, one line in `BUILTIN_TARGETS` ([guide](ADDING_A_TARGET.md)) |
| a client's app | a `targets:` entry in `config.yaml`; no code |
| a free model or key | an entry in `config/models.yaml`; no code |
| a sector | one file in `trellis_data/taxonomy/` and its cases; no code |
| a security test | one YAML attack spec (phase 4) |
| a product | a new package that depends only on core, plus one line in `trellis_cli/main.py` |

## Naming

- Packages: `trellis_<product>`. Folders are plural nouns for collections (`graders`, `targets`).
- Use cases are verbs (`RunEvaluation`, `ImportReview`) with one `execute` method.
- Ports are plain nouns (`Target`). Adapters say what they use (`JsonlResultStore`).
- Case ids: `<sector>-<area>-<number>`, such as `bfsi-crd-001`. Ids are never reused.
- Commands: `trellis <product> <verb>`. Anything that writes in bulk shows its plan first and needs
  `--yes`.

## Old names

Version 0.2 still accepts the old import paths (`trellis_core/_compat.py`) and command names
(`trellis_cli/main.py`). Both go away in 0.3.
