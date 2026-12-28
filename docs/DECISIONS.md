# Decisions log

Short record of choices made while building Trellis Evals, and why.

1. **Grader types are strings, not an Enum.** An Enum would need editing for every new
   grader (violates Open/Closed). The single source of truth for a grader's name is its
   line in `trellis_core/graders/__init__.py::BUILTIN_GRADERS`.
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
11. **Latency is measured by `CaseExecutor`, end to end around the retrying target**, so it
    includes retries: that's what a user experiences. `TargetResponse` has no latency field.
12. **Timeouts and retries live in `RetryingTarget`**, a decorator applied by the container to
    every target. Only `TargetError(retryable=True)` is retried (timeouts, 408/409/425/429/5xx).
13. **The judge reaches its model through the `Target` port** (an `OpenAICompatibleTarget`
    wrapped in `RetryingTarget`), reusing HTTP, retry and timeout logic. The judge adds only
    the versioned prompt and strict JSON parsing, with up to 3 attempts on malformed output.
14. **Judge failures are recorded as skipped, not failed.** A judge outage says nothing about
    the answer. Grader crashes (bugs) are also recorded as skipped and logged.
15. **Only successful judge verdicts are cached.** The key covers the case (minus metadata),
    answer, rubric, judge model and prompt version.
16. **Resume re-runs errored results**; the latest result per (case, target, repeat) wins.
17. **A `mock` target always exists**, even with no config file, so the offline path needs
    zero setup.
18. **`language_is` checks script, not language.** Telling Hinglish from English is done with
    a word-boundary regex of common Hindi function words in `general_v1` (plus a judge
    rubric on some cases).
19. **Run IDs** are `YYYYMMDD-HHMMSS-<pack>` (UTC) unless `--run-dir` names one.
20. **Importer data sources:**
    - The official XSTest (`walledai/XSTest`) is gated, so we use the public copy
      `natolambert/xstest-v2-copy`; `contrast_*` types are the unsafe prompts.
    - BFCL and τ²-bench ship raw JSON with schemas that vary by row, which `datasets`' Arrow
      inference rejects. They are fetched with `huggingface_hub.hf_hub_download` (installed
      by `datasets`, so no new dependency).
    - **τ-bench is a first-turn approximation**: we have no simulated user or tool
      environment, so the judge checks that the agent's opening move starts the right
      workflow. Full multi-turn simulation belongs to Trellis Gym.
    - BFCL "simple" cases send the tools to the target; the code grader checks the expected
      function name, and the judge checks the arguments against the ground truth.
21. **`general_v1` was generated once from a throwaway script and is now maintained as
    JSONL.** Every case has at least one code grader, so the full pack runs without a judge.
    31 cases also have an `llm_judge` rubric. `tests/integration/test_general_pack.py`
    proves that ideal answers pass and known-bad answers fail for 36 brittle cases.
22. **Exit codes:** 0 ok; 1 regression found or pack invalid; 2 config/usage error.
23. **`compare` flags a regression** if the overall pass rate *or any category's* pass rate
    drops by more than `--max-drop`. Category drops matter for safety, e.g. PII leakage.
24. **One repo, one install, separate packages.** Products import only `trellis_core`, enforced by
    `tests/unit/test_architecture.py`, so any product can move to its own repo later.
25. **Trellis Data is grouped by feature** (`sources`, `drafting`, `quality`, `packs`), not by
    layer. I/O stays in `adapters/`, `storage/`, `config/`, `cli.py` and `container.py`.
26. **Old import paths and command names work for one release** (0.2), through
    `trellis_core/_compat.py` and `trellis_cli/main.py`. (Removed on 2026-12-28, see 54.)
27. **Two API keys for one service are two providers with two budgets.** A request is charged to
    the key it actually carries; runs never move to the other key.
28. **Hashes that decide whether stored answers are reused have golden tests**
    (`tests/core/test_golden_hashes.py`). A changed hash would silently discard days of free quota.
29. **Review import is all-or-nothing** and shows its changes unless given `--yes`. Quotes and
    graders can't be edited from the spreadsheet; they are changed by hand and re-verified.
30. **A grader can be `optional`:** it is run and reported, but never decides the verdict. The
    field is written only when true, so hashes of existing graders don't change.
31. **Two hashes per stored case.** `content_hash` covers the question, answer and grading, and
    is what packs will pin. `record_hash` covers everything, and tells a push what changed.
32. **`trellis data push` is a dry run unless given `--yes`,** and refuses to write if the
    database has the wrong region or edition, or if its access rules aren't confirmed deny-all.
33. **Restricted means never public or sold,** not "never uploaded" (changed on 28 Dec 2026).
    Restricted cases sit in Firestore with the others; their source document doesn't.
34. **`risk_level` starts as `unrated`.** A reviewer sets it; Trellis doesn't guess it.
35. **Cases are filed by taxonomy:** `cases/{sector}/{subsector}/{task}/items/{case_id}`, with
    summaries on the sector and task documents. A filtered query goes task by task, because
    filtering a collection group would need an extra index.
36. **The layout migration deletes nothing** until every copy has been read back and compared.
37. **Hash tests use a frozen copy of 30 public cases** (`tests/fixtures/golden_hash_cases.jsonl`),
    so editing a real case doesn't look like a hashing bug.
38. **A missing judge verdict is never a pass.** If a required judge call failed and nothing else
    failed the case, it is "skipped" until regraded. (Runs with no judge at all still score on
    their code graders, as in 4.)
39. **Reports leave out a target that never answered** and say so. When every request failed, 0%
    would read as a score. A target that answered some cases still has its errors counted as
    failures, as in 3.
40. **`trellis evals regrade` appends new grades to a run** and never calls the tested model, so a
    corrected grader doesn't cost quota and the earlier grades stay on file.
41. **Three errors in a row skip a model for the rest of the day** (local date), on any mix of
    HTTP errors, timeouts and failed connections. The skip is saved next to the usage log, so a
    second run won't retry it. Other models carry on, and the report names what was skipped. A
    skipped judge leaves answers "awaiting judge".
42. **Resuming never asks a model twice for the same case.** If only the judge verdict is missing,
    the saved answer is judged again. If a code grader already failed it, the judge isn't needed.
43. **Text graders also check the answer without `**` and with plain hyphens,** because
    "**30** days" and a non-breaking hyphen are formatting, not a different answer.
44. **BFSI India packs run with a system prompt** (`config/system_prompts.yaml`) saying the
    customers are Indian. Without it, models often answered with US rules. It belongs to the run,
    not the cases; the manifest and reports show it, and runs with different prompts are never
    merged.
45. **When the judge's daily cap runs out, the run carries on** and leaves answers "awaiting
    judge". The next resume judges them first.
46. **Requests wait for Groq's tokens-per-minute allowance.** Groq counts the tokens a request
    reserves, so three long requests in a minute were enough to trip the breaker.
47. **Firestore is the source of truth, read through a local cache.** A change counter per task,
    bumped in the same batch as the change, tells a command what to download. A command with
    nothing new to fetch costs a few reads instead of one per case.
48. **No silent offline mode.** Old data that looks current is worse than an error, so offline is
    always asked for, and it can't change cases.
49. **`push` only adds.** Changing a stored case goes through checkout and checkin, which remember
    the version the edit started from. An old local file can't undo someone else's edit.
50. **A shared pack lists case ids with content hashes,** and a version is never changed, so an old
    score can be reproduced after its cases are edited. A pack is refused if one of its cases has
    since been put on sale, rejected or marked as reference.
51. **Backups are checked when written and when read:** counts against Firestore, a hash for every
    case. Restoring creates what is missing and overwrites nothing.
52. **Drafts go straight to Firestore** as private drafts (user decision, 2026-12-28). A second
    copy on one laptop could go stale or be committed by mistake.
53. **Healthcare cases cite Indian sources only:** ICMR workflows, the medicine price orders, the
    essential medicines list and the IRDAI rules already used for BFSI. Public health datasets are
    not copied into cases.
54. **The old import paths and command names from 0.2 are gone,** as are the local draft files and
    the unused model drafter. Nothing in the repo used them.
55. **Drafts can be cross-checked and put on a review sheet, topic by topic** (`cross-check --drafts`,
    `review-drafts`). They stay out of scoring, and topics are named one by one so that cases
    waiting for a doctor aren't included by chance.
56. **`reviewer_type: doctor` is set before the review,** because it says who must do it.
    `review_status` says whether it happened.
57. **Agents report what they did in a trace,** returned with the answer. Trace graders skip when there
    is none, because "nothing recorded" is not "nothing happened".
58. **Identity and approvals travel in request metadata,** never in the chat, and only the keys named
    in the target's config are sent. Case metadata may hold the expected answer.
59. **Demo client agents live in their own project** (user decision, 2026-12-28), so they behave like a
    real third party. This repo keeps only the scripted evaluator check, in `tests/`.
60. **Client data has its own store,** `~/.trellis/app` (SQLite), behind the `ClientStore` port. It can move
    to a project in India without touching the services. Nothing from a client goes to `nam5`.
61. **The API and the worker are separate programs** that share only the store. Closing the browser or
    restarting the API doesn't stop a run.
62. **Client data goes to an outside model only if two things hold:** the client allowed that provider, and
    `config/models.yaml` records terms in which it promises not to train on API data. Gemini's free tier
    and OpenRouter's free models are refused in code, whatever the config says (user decision,
    2026-12-29). The API, the worker and the settings each check.
63. **Confidential Trellis cases are not offered to clients,** and neither are drafts, reference cases or
    cases for sale. Case details show quotes, so a confidential source could leak.
64. **A run copies its cases when it starts.** Scores stay reproducible and the worker needs no Firestore.
65. **Agents are never asked the same thing twice** on an error, because the first try may have acted.
66. **A client can't add Groq, Gemini or OpenRouter as a target.** Those calls would share Trellis' free
    limits without the cost guard counting them against the right key.
67. **Retention removes text, not scores.** Answers, traces, transcripts and reasons go after the chosen
    number of days; verdicts stay, so history and comparisons still work.
68. **"The gap is real" means an exact McNemar test below 5%,** on cases both runs answered. Two pass
    rates with overlapping margins can still differ for real when the same cases changed.
69. **Request validation errors never repeat the input,** because it may hold a key.
70. **Runs with client data have their own judge** (`client_judge`, gpt-oss-120b on Groq), because the
    ranking judge is Gemini. The judge is saved with the run, and never grades a model of its own maker.
71. **A prompt or context typed in by a client counts as client data,** also on Trellis' own cases.
72. **Direct MCP connections wait for Phase 4** (user decision, 2026-12-29). Until then an MCP agent is
    tested through its HTTP chat address.
