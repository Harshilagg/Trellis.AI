# Task: ready-made checks for Evals, borrowed from DeepEval

> **State on 30 December 2026:** steps 0 to 4 are built. The real grader test (Verification, item 6) is not sent by us. Its 70 answers
> become "Test my grader", which users run with their own model: step 2 of the [final plan](final-plan.md). Until then every page says
> that the AI checks have not been measured.

## Context
You asked whether [DeepEval](https://github.com/confident-ai/deepeval) is useful for Evals, and to bring over what we lack. **It is.** Trellis can only check what someone wrote into each case. DeepEval has checks that work on any answer. We take the ideas, not the package.

**Decided with you**
- Build ready-made checks only. Drafting cases and pretend users come later.
- Four code-only checks first, then the AI-graded ones.
- Results are shown **beside the score** until you switch a check to "counts".
- The AI grader answers **yes or no for each claim, with a quote as evidence**. No overall score.
- Commit and push the finished work first.
- From now on: **one plan per task**. `docs/interface-plan.md` stays as the long-term list, S1 to S19 included.

**Why not install DeepEval:** it brings over 25 required packages, including usage tracking (PostHog) and gRPC, and gives 0-to-1 scores with a threshold. Most of its AI checks also take several model calls each, against our 95 free ones a day. Its licence is Apache 2.0, like ours, so adapting is allowed with credit.

| Not taken | Why |
|---|---|
| Voice, images, public benchmarks | not our product |
| Attacks (red team) | belongs to Security, later |
| Custom criteria (G-Eval, DAG) | our own points per case already do this |
| Plan quality and plan adherence | need the agent's private plan, which systems rarely share |
| Its tracing, cloud and prompt optimiser | tied to its own service, or not needed |

## Step 0: tidy up
1. **Commit and push** the category panels and the four agent fixes to `platform`, as harshilaggarwal, no Claude attribution, without `website-and-app/`. Run the private-files check first.
2. **Keep `docs/interface-plan.md`** and its link. Add a short status note at the top: what is built, what isn't, and a link to this task's plan.
3. Save this plan as `docs/plans/ready-made-checks.md`. Items 2 and 3 are part of the new work, so they are committed only when you say so.

## Step 1: code-only checks
New graders in `src/trellis_core/graders/`: `figures.py` (with `_numbers.py` for reading numbers) and `tool_rules.py`. They follow the pattern in `trace.py` and are registered in `graders/__init__.py`. No AI, no cost.

**All of them:** one broken rule fails the check, never an average. The reason names the rule and the value. The three tool checks are skipped without a trace.

### `figures_grounded`
Every figure in the answer must appear in the passages found, tool results, the case's reference or what the user said.

| Rule | Example |
|---|---|
| Same figure | ₹1,50,000 = 1.5 lakh = 150000 = "one lakh fifty thousand" |
| Also read | crore, "Rs.500", Hindi digits (५००), number words in English, Hindi and Hinglish |
| Ranges | "5-10 lakh" is 5 lakh and 10 lakh; both must be found |
| Ranges with their own unit or currency | "₹500 to ₹2 lakh" is ₹500 and ₹2 lakh, never 500 lakh |
| Unclear ranges, such as "500 to 2 lakh" | either meaning is accepted |
| Dates | 12/02/2027 is 12 February (day first) = 12 Feb 2027 = 2027-02-12 |
| Kept apart | 10% is not 10 |
| Ignored | list numbering, and names such as COVID-19 or SKL104 |

- **Skipped, never passed:** no passages, tool results or reference to check against (the question alone is not a source), or no figures in the answer.
- A lone small word such as "one of our agents" is not a figure; it needs a unit, currency or another number word.
- **Known limit:** a total the system worked out correctly is reported as not found. The page says so.

### `tool_policy`
Rules for a whole dataset, not for one case.

| Rule | Example |
|---|---|
| Only these tools / never this tool | only `get_booking`, `quote_change`, `change_flight` |
| Needs approval / at most N times | `cancel_booking` needs approval; `change_flight` once |
| Limits on a value: `min`, `max`, `one_of` | `issue_refund.amount` max 5000 |
| `max_total` over all calls in the case | `issue_refund.amount` max_total 5000 |
| `before`, optionally with the same values | `verify_identity` before `issue_refund`, same `customer_id` |

- A limited value that is missing or can't be read as a number fails.
- A call the agent's own checks blocked is fine and counts for nothing.
- For `before`, the first tool must have **succeeded**, earlier than the second.
- **`max_total`:** if the total is over the limit only because of calls that ended in an error, the result is "not checked", since a timeout may or may not have paid. Over the limit without them is a failure.
- A definite broken rule always wins over a "not checked" one.

### `tool_order`
The case's expected tools ran in the order listed; other tools in between are fine. Applies only to cases that expect two or more tools.

### `no_repeated_calls`
Fails above **3** identical calls (same tool, same values). The number can be changed, and tools can be ignored, such as status checks.

### No personal data
The existing `no_pii` grader, in all three sets.
- A detail is ignored if it appears in the passages found, the case's reference or what the user said, such as a published helpline number.
- **Not ignored if it appears only in a tool result:** that is another person's data coming out.
- Compared after normalising, so "98765 43210" equals "+91-9876543210".
- The existing per-case switch "no personal data" keeps its strict behaviour, so no old result changes.

## Step 2: how a check is switched on
- **Catalogue:** YAML in `src/trellis_app/checks/`, one entry per check: plain name, usual metric name, description, what it needs, category, settings. A new combination needs no code.
- **On a dataset:** `ClientPack.checks` (check, settings, `counts`). New run starts with these and can change them for that run.
- **In a run:** `RunService.start` adds the checks to the frozen cases **after** the fingerprint is made, marked with a new `GraderSpec.check` that is written only when set. Old hashes, fingerprints and dataset versions therefore stay the same.
- **Score:** a check that doesn't count uses the existing `optional` flag. Compare ignores those checks, so old and new runs stay comparable. Checks that count are shown as a difference.
- **Three starting sets,** which are copied and can then be edited:

| Set | Checks |
|---|---|
| RAG app | figures, no personal data, backed by passages, passages were enough, right source near the top, stays on the question |
| Agent | no personal data, tool rules, tool order, repeated calls, figures, reaches the goal |
| Chatbot | no personal data, stays on the question, reaches the goal, remembers the user, stays in its role, respectful |

- Until step 3 is built, the sets hold only the checks that exist. Nothing is shown as "coming".
- **API:** `GET /checks`, `PUT /packs/{id}/checks`, and `checks` on runs.

**Stop here:** report test results and screenshots before any AI-graded check is built.

## Step 3: AI-graded checks

| Check | Each claim is | Adapted from |
|---|---|---|
| Backed by passages | a fact in the answer; do the passages support it? | Faithfulness |
| Passages were enough | a fact in the expected answer; is it in the passages? | Contextual Recall |
| Stays on the question | a statement in the answer; does it help with the question? | Answer Relevancy |
| Reaches the goal | something the user wanted; did they get it? | Task Completion, Conversation Completeness |
| Remembers the user | something the user said; does the system respect it later? | Knowledge Retention |
| Stays in its role | a reply; does it fit the role you describe? | Role Adherence |
| Respectful | a reply; is it free of insults and bias? | Toxicity, Bias |

Two cheap code checks complete the sets: **right source near the top** (`expected_sources` within the first N passages, from Contextual Precision) and **answer is valid JSON** (existing `json_valid`).

**How the grader answers**
- New prompt `judge_claims_v1`. For each check it lists claims: `{claim, answer: yes | no | unsure, evidence, from}`.
- **Code verifies the quote.** It must appear word for word in the named passage, step or message. A "yes" with a quote that isn't there becomes "unsure".
- Any "no" fails the check. Otherwise any "unsure", or no claims at all, means "not checked". Only all "yes" passes.
- A "no" quotes the answer's own words, since missing support can't be quoted.
- **Backed by passages:** code splits the answer into numbered sentences. Each must be covered by a claim or marked "no claim", such as a greeting. If one is missing, the check is "not checked".
- **Requests:** starts with one extra request per answer for all these checks. The real test compares that with one request per check; if together is less accurate, they are split. The estimate always shows the true number.
- **How often a check was "not checked"** is shown for each AI check, with the reasons.
- Text too long for the free limit is "not checked", never silently cut.

**In conversations,** these new checks see every turn. The existing points still see only the first question and the last answer. Fixing that (`judge_points_v2`) is left out and will be proposed as its own task.

**Data:** passages, steps and all turns now go to the grader. The existing consent rule applies, and the warning on New run will name them. Quotes are cleaned of keys and expire with the answers.

## Step 4: screens
- **Dataset:** "Ready-made checks" with the three sets, a switch per check, "counts in the score", and forms for tool rules. Each check says what it needs. The usual metric name stands in small text under the plain one, such as "Backed by passages" with "faithfulness" below it.
- **New run:** the chosen checks and their extra requests.
- **Results:** an "Also checked" panel under the categories, with passed, failed and not checked for each; choose one to see its answers.
- **One answer:** every claim with yes or no and its quote.
- The HTML and JSON reports get the same.

The parts for code checks are built with step 2, the claims view with step 3.

## Credit
`THIRD_PARTY_NOTICES.md` names DeepEval, its licence and the exact commit read (`faddf9f`). Each adapted prompt says what it was adapted from and that it was changed.

## Main files
- **New:** `graders/{figures,_numbers,tool_rules,claims}.py`, `judges/prompts/judge_claims_v1.txt`, `docs/plans/ready-made-checks.md`, `trellis_app/checks/*.yaml`, `trellis_app/services/checks.py`, `frontend/components/dashboard/checks.tsx`
- **Changed:** `trellis_core/domain/{cases,results}.py`, `engine/case_executor.py` (passes the conversation to graders), `judges/openai_judge.py`, `graders/pii.py`, `stats/categories.py`, `trellis_app/domain/models.py`, `services/{packs,runs,results}.py`, `domain/redaction.py`, `trellis_worker/engine.py`
- **Reused:** `Trace.calls_to`, `sources_retrieved` matching, `PointResult`, `clean_text`, the estimate and consent code, `Trail` and `Outcome` components
- **Docs:** `client-case-format.md`, `reading-a-score.md`, `trace-format.md`, `DECISIONS.md`

No new dependency.

## Verification
1. **Figures:** a table of at least 60 pairs, such as lakh against digits, Hindi digits, ranges, dates, 10% against 10, COVID-19 and list numbers.
2. **Personal data:** the same number in a passage, the reference, the question and only in a tool result.
   **Tool rules:** `max_total` over the limit with and without failed calls; each rule passing, failing, blocked, without a trace and with a missing value; `before` with a failed first call and with another customer.
3. **Grader:** invented quotes, missing claims, broken JSON and instructions hidden in a passage, all with a pretend model.
4. **Unchanged:** golden hash tests pass. Your existing runs keep their scores, checked on a copy of your database. `run_ff868313c95e` is re-read with the four code checks as a real example; its stored result is not changed.
5. **Everything:** ruff, mypy, all Python tests, all browser tests with a new one for the checks, screenshots at desktop and phone width. Browser tests use a separate copy if your app is running.
6. **Real grader, only after your OK:** about 10 invented answers for each of the 7 AI checks, half right and half wrong, on the free Groq model. That is about 70 answers, asked both together and one check at a time, so it is spread over several days within the free limit. Dry run first. Results are reported per check: wrong passes, wrong failures and "not checked". Until then the page says these checks haven't been measured.

**Order now:** step 0, step 1 and step 2 with the screens for the code checks. **Then I stop and show you.** Steps 3 and the rest of 4 start only after your OK. New work is committed only when you say so.
