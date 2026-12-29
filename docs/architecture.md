# Architecture

Trellis is one repo with separate products on a shared core. Data, Evals and Security can be used
or sold together or apart, because **a product never imports another product**.

```mermaid
flowchart TD
    FRONT["frontend<br/>Next.js: website and apps"] -->|"HTTP API only"| API
    CLI["trellis_cli<br/>the trellis command"] --> DATA & EVALS & SEC & API & WORKER
    API["trellis_api<br/>REST API, this computer only"] --> APP
    WORKER["trellis_worker<br/>runs the queue"] --> APP
    APP["trellis_app<br/>client targets, packs, runs"] --> CORE
    DATA["trellis_data<br/>sources to verified cases"] --> CORE
    EVALS["trellis_evals<br/>leaderboards, comparisons"] --> CORE
    SEC["trellis_security<br/>(phase 4)"] -.-> CORE
    CORE["trellis_core<br/>shared engine"]
```

## The dependency rules

`tests/unit/test_architecture.py` fails the build if one is broken.

1. `trellis_cli` may import every package. Products import only `trellis_core`. Core imports none
   of them. `trellis_worker` runs `trellis_app`'s jobs and `trellis_api` serves it; neither
   can import `trellis_data`. The screens are in `frontend/` and use only the API.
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
| `quality/` | verification, cross-check, review sheet export and import |
| `packs/` | pack building |
| `taxonomy/` | one YAML file per sector: subsectors and tasks |
| `sync/` | push to Firestore, and the catalogue of cases and gaps |
| `storage/`, `config/` | case stores (files, Firestore), domain and model configuration |
| `domain/`, `ports.py` | models and interfaces shared by the folders above |

## The client product

| Part | Holds |
|---|---|
| `trellis_app/domain/` | models, the client case format, redaction, estimates |
| `trellis_app/services/` | all logic: accounts, targets, packs, runs, results, data controls |
| `trellis_app/ports.py` | `ClientStore`, `WorkerStore`, `SecretStore`, `CaseLibrary`, `ModelBudgets`, `Prober` |
| `trellis_app/storage/`, `adapters/` | SQLite, the system keychain, HTTP |
| `trellis_worker/` | takes a job, runs it with the core engine, saves each answer at once |
| `trellis_api/` | routes only: read the request, call one service, return its model |
| `frontend/` | the website, Evals and Security ([guide](WEBSITE.md)) |

**Who is asking.** There is no sign-in. The first start creates one user and one workspace, and `trellis_api/auth.py`
answers every request as that user, or as the owner of its API token. Every client record holds a `workspace_id` and a
`user_id`, so a sign-in later replaces one function (`_who`) and no table. A workspace also says which products are on.

**What keeps others out.** Both servers listen on `127.0.0.1`, answer only to that name and `localhost`, and refuse
changes that come from another website. On any other address they don't start without `TRELLIS_ACCESS_PASSWORD`, and
then ask for it on every request. The API and Next.js each check all of this, so neither is a way around the other.

**Separation.** `trellis_app` can't import `trellis_data`, and the other way round. An exported client
case is marked `origin: client`, and `trellis data push` refuses it. So a client's case has no path
into Trellis' packs, catalogue or any pool.

**A run is frozen when it starts.** Its cases are copied into the client store. The worker therefore
never reads Firestore, an old score can be reproduced, and changing a pack doesn't change a run.

**Jobs.** `queued → running → done`, or `paused_for_quota` (with a resume time), `failed`, `cancelled`.

- One job per workspace runs at a time.
- The worker sends a heartbeat. After 60 seconds without one, another worker takes the job over and
  asks only what has no saved answer.
- An agent or MCP server gets each question once, because repeating it could repeat an action.
  Other systems get one retry.
- Five failures in a row stop the run, so a system that is down isn't flooded.

**A worker at the client's site (planned).** `WorkerStore` is the only part of the store a worker uses:
claim a job, read its frozen cases, save answers, report progress. To run one inside a client's
network, implement that port over HTTP. Questions, answers and keys then need not leave it.

## Where cases are stored

| Data | Where |
|---|---|
| Trellis' own cases, shared packs, taxonomy and source details | Firestore, region `nam5` (United States) |
| Local copy, weekly backups, files being edited | `~/.trellis/cache`, `backups`, `edits` |
| The 30-case public sample | this repo, `packs/` |
| Source documents (PDFs, extracted text) | local only; never in Firestore |
| Client data | `~/.trellis/app/client.sqlite` on this computer; later a **separate** project in `asia-south1` (Mumbai) |

**Client data never goes into the `nam5` project.** A Firestore region can't be changed later, so
the move to Mumbai is a new adapter for `ClientStore`, never a collection in `nam5`.

```
cases/{sector}                                        summary: counts by pool, review status, origin
cases/{sector}/{subsector}/{task}                     the same, plus the task's status
cases/{sector}/{subsector}/{task}/items/{case_id}     one case
  .../items/{case_id}/revisions/{content_hash}        its older versions
taxonomy/{sector}   sources/{source_id}   usage/{date}
state/{sector}                                        a change counter per task
packs/{name}/versions/{n}/chunks/{i}                  the case versions in a pack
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

`config/firestore.yaml` names the expected region and the daily caps. Every command that changes
cases checks the region, the edition and the access rules first. It refuses to write unless the rules are
confirmed to deny everyone but the service account (`firebase/firestore.rules`).

### New cases are drafts

No case file is kept in the repo folder, not even a draft. `trellis data push FILE` takes a file of
`{"home": "sector.subsector.task", "case": {...}}` lines from `~/.trellis/tmp`, verifies it, saves
the cases as `review_status: draft` in the `private_test` pool, reads them back and deletes the
file. A draft is never scored, packed or counted as scorable. It stops being a draft when a review
sheet accepts or edits it, and that is refused while the case fails `verify`.

### How commands read and change cases

Every command works on the shared cases through `CachedCases`:

1. It reads one change counter per sector, then downloads only cases saved since the last sync, and
   only for tasks whose counter moved.
2. It reads everything else from the local cache.
3. Saving checks that nobody changed the case in the meantime. If someone did, nothing is saved.

If Firestore can't be reached the command stops; it never switches to the local copy by itself.
`trellis --offline ...` (or `TRELLIS_OFFLINE=1`) reads only the cache and refuses changes.

| To | Run |
|---|---|
| Add new cases | write them to `~/.trellis/tmp/NAME.jsonl`, then `trellis data push FILE` |
| Edit stored cases | `trellis data checkout --case ID`, edit the file, `trellis data checkin FILE` |
| Save a fixed pack version | `trellis data create-pack NAME --home bfsi.payments` |
| Run it | `trellis evals run --pack shared:NAME@1 ...` |
| Check drafts with the free models | `trellis data cross-check -d healthcare --drafts TOPIC` |
| Make a review sheet of drafts | `trellis data review-drafts -d healthcare --topic TOPIC --name SHEET` |
| Back up now | `trellis data backup` (also runs by itself once a week) |
| Unpack a backup | `trellis data restore FILE --to FOLDER` |
| Put back what is missing in Firestore | `trellis data restore FILE` (never overwrites) |

`push`, `checkin`, `create-pack` and a restore to Firestore only show their plan until you add
`--yes`. Packs, runs of shared packs and the cross-check leave out or refuse draft, reference,
`for_sale` and rejected cases. Only `--drafts` lets the cross-check read drafts, and only those.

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
- **Not answered is not failed either.** When a target is unavailable (no connection, a timeout, HTTP
  408, 429, 502, 503 or 504), the case is listed as "not answered" and is in no pass rate.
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
