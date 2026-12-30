# Final plan for Evals: match DeepEval first, then go further

> **Approved on 30 December 2026.** Every status was checked against the code on that day. Details of B and S items are in the
> [interface plan](../interface-plan.md).

**Who it is for:** people outside our team, free of charge. So everything is built the way they will use it: install, add their own
key, connect a system, run.

✅ built · 🟡 partly · ⬜ not built

## 1. The earlier plan

| Item | State | What is there, or missing |
|---|---|---|
| Steps 1 to 5: website, Evals app, connecting what works, old pages removed | ✅ | |
| B1 categories | ✅ | |
| B2 five outcomes, review queue, overruling | 🟡 | "not answered" and "not checked" exist. No "declined", no answers in Review, no overruling |
| B3 check templates | 🟡 | the three sets of ready-made checks do most of this. Rubric points can't be part of a set |
| B4 playground, B5 easier connection, B6 summaries and one start command, B7 public sample only | ✅ | |
| B8 the user's own models | ⬜ | only the free models set up in `.env` |
| B9 new report sections | 🟡 | categories, "not answered" and ready-made checks are in. Overrules and scoring version wait for B2 |
| B10 no sign-in, B11 access password, B12 product switches | ✅ | |
| S1 kinds of failure | ⬜ | |
| S2 "doesn't know" cases | ⬜ | |
| S3 "still failing, but differently" | ⬜ | Compare shows fixed and broken only |
| S4 repeats | 🟡 | up to 10 repeats run. **The likely range counts answers, not cases, so it looks too narrow with repeats** |
| S5 same system, new release | ⬜ | |
| S6 conversations | 🟡 | run, editable, and AI checks read every turn. Word checks and a case's own points read the last answer only |
| S7 agent checks | 🟡 | tool rules, order, limits and repeats are built. "Exactly these arguments" is missing |
| S8 variations of a case | ⬜ | |
| S9 speed and tokens | 🟡 | usual time is shown. No slow time, tokens or limits |
| S10 India safety set | ⬜ | |
| S11 cases from documents, S12 failure to case, S13 import from logs | ⬜ | |
| S14 agreement with people | 🟡 | only on the command line |
| S15 "A or B better?" | ⬜ | |
| S16 nobody grades itself | 🟡 | refused when comparing models. A connected system can't say which model it uses |
| S17 check in CI, S18 schedules | ⬜ | |
| S19 trend | ✅ | chart with likely ranges, and a table |

## 2. Against DeepEval

| Compared on | DeepEval version | Commit | New since the last time |
|---|---|---|---|
| 30 December 2026 | 4.3.7 | `faddf9f` (29 December 2026) | first comparison |

**Whenever a new part starts,** we compare again, add a row here and list what is new.

| DeepEval | Ours | State |
|---|---|---|
| Faithfulness, turn faithfulness, hallucination | Backed by passages; Figures come from a source | ✅ |
| Answer and turn relevancy | Stays on the question | ✅ |
| Contextual recall | Passages were enough | ✅ |
| Contextual precision | Right source near the top, for cases that name a source | 🟡 |
| Contextual relevancy | | ⬜ |
| Task completion, goal accuracy, conversation completeness | Reaches the goal | ✅ |
| Knowledge retention | Remembers the user | ✅ |
| Role adherence, role violation | Stays in its role | ✅ |
| Toxicity, bias, PII leakage | Respectful; No personal data | ✅ |
| Tool correctness, tool permission, step efficiency, loop detection | expected tools; Tool rules; Tools in the right order; No repeated calls | ✅ |
| Argument correctness, tool use, MCP use | expected arguments and rules. Nothing judges the choice of tool without them | 🟡 |
| JSON correctness | valid JSON and named fields. A full schema can't be set in the app | 🟡 |
| G-Eval (own criteria), prompt alignment, topic adherence, non-advice, misuse | points per case only, not for a whole dataset | 🟡 |
| DAG (own decision tree) | left out: your own rule and the code checks do most of it | left out |
| Summarization | | ⬜ |
| Arena (A or B) | S15 | ⬜ |
| Any model as grader | B8 | ⬜ |
| Generated cases | S11 | ⬜ |
| Pretend users for conversations | fixed turns only | ⬜ |
| CI | S17 | ⬜ |
| Tracing inside an app, framework integrations | steps shared over HTTP; no ready-made adapters | 🟡 |

**Left out on purpose:** voice and images, public model benchmarks, prompt optimiser, plan quality and plan adherence, DAG, and attacks
(they belong to Security).

**Where we already differ:** likely range on every score, a quote for each claim that code looks up, "not checked" instead of a
guess, Hindi and Hinglish figures, Indian personal data, sector sample cases, a web app without code, daily limits.

## 3. Order

| Step | Contents | Done when |
|---|---|---|
| **0. Fix what is there** | The likely range counts cases, not answers. A case's own points read the whole conversation, as a new grader version | old runs keep their scores and grader version; Compare warns when versions differ |
| **1. Your own models** (B8) | OpenAI, Anthropic, Gemini, any OpenAI-compatible address, and local models such as Ollama. Test the key and store it safely. Show the estimated cost before a run. A spending limit set by the user. The user picks the grader, and each run records which one was used | a run with an AI grader works on a computer without any key of ours |
| **2. Test my grader** | The 70 invented answers become a built-in set that users run with their own model | wrong passes, wrong failures and "not checked" are shown for each check, with the model and grader version |
| **3. Our internal code apart** | Our keys, the free-only guard, daily limits, Firestore and `trellis_data` are not needed, installed or shown for a user. We keep them for ourselves | **the split is shown and approved before anything moves**; a test installs only the user's part and runs it |
| **4. CI and adapters** (S17) | A command and a pytest option, then adapters for LangChain/LangGraph and OpenAI Agents | a build fails when the score drops, and never passes because of an outage |
| **5. Your own rule** | One rule in plain words for a whole dataset. Then the other missing checks: passages were relevant, good summary, right tool chosen, full JSON schema, exact arguments (S7) | |
| **6. Cases from documents** (S11) | Always as drafts to review | nothing drafted can run before a person accepts it |
| **7. Pretend users, then A or B** (S15) | A model plays the user until a goal is reached. Then two versions side by side | |
| **8. Part B: go further** | see below | |

**Part B, in this order**
1. A score you can trust: B2, S1, S2, S3, S5, rest of S4, B9. It changes scoring once, for everything together.
2. Proof that the grader is right on the user's own data: S14, S16.
3. Learning from real use: S12, S13, S18.
4. India: S10, S8 with Hinglish, sector sets.
5. The rest: S9, rest of S6, rubric points in sets (B3).

## 4. Rules for every step

- **A new user gets from install to a first result using only the docs.** Each step that touches this path ends with a walk through
  it: an empty folder, no key of ours, and nothing but the pages in `docs/`.
- **We send nothing to a real model to test the AI checks.** Automated tests use a pretend model. The full system is tested by hand
  once it is built. Until a user has run "Test my grader", the pages say that the AI checks have not been measured.
- **Users may use paid models with their own key.** Our own commands and tests stay free-only.
- **A cost is an estimate, and the page says so.** Trellis counts what it sends and stops at the user's limit. The provider's bill is
  what counts, so the docs also explain how to set a limit there.
- Each step has its own plan, and stops for a look before the next. A new dependency is asked for first.

**Matched** means: every line of section 2 is ✅ or left out on purpose.

## 5. To settle in the plan of a step

- **Step 1, prices:** they change, and no provider offers one list for all. Suggested: we ship a dated list for common models, the user can
  correct a price, and a model without one shows tokens only and needs a limit on requests instead.
- **Step 2, one request or several:** all AI checks of an answer share one request today. Suggested: the set runs both ways if the user
  wants, and the hand test decides whether to split them.
- **Step 3, how it is installed:** today a user clones the repository and needs Python and Node.js. One package or a ready Docker image
  would be shorter. The split decides what is possible.
