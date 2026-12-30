# Interface plan

> **State on 30 December 2026.** This is the long-term list. Each task now gets its own plan in [plans/](plans/).
>
> - **Built:** steps 1 to 5 (website, both apps, every Evals screen, the API on its own port), B1 (seven categories), clearer tool
>   results, and "Reset before each run".
> - **Current task:** [ready-made checks](plans/ready-made-checks.md). Its code checks are built and cover the tool rules of S7. Its
>   AI-graded checks are not.
> - **Not built:** B2 (outcomes and overruling), B3 (check templates), B8 (your own models), B9 (new report sections), and the rest of
>   S1 to S19 in section 9.

A public website, and one app per product, built on the API that exists today. Section 8 records the
decisions.

Status: approved on 29 December 2026, with the split into `/evals` and `/security` and without sign-in (sections 1, 2,
5, 6, 7 and B10 to B12). Steps 1 to 4 are built. Steps 8 to 12 (section 9) are proposed.

## 1. Site map

### Website

| Page | Address | Question it answers |
|---|---|---|
| Home | `/` | What does Trellis do, and what would I see? |
| Evals | `/products/evals` | How does it test my AI system, or compare models? |
| Security (coming soon) | `/products/security` | What is planned, and what can't it do yet? |
| Data | `/products/data` | Which cases can I use today, and can I bring my own? |
| Teams shipping AI apps | `/solutions/ai-apps` | How do I check a release before customers see it? |
| Teams building or choosing models | `/solutions/models` | Which model does better on my cases? |
| BFSI | `/solutions/bfsi` | What is there for Indian banking, payments, lending and insurance? |
| Healthcare | `/solutions/healthcare` | What can I do today, and what is still being prepared? |
| Docs | `/docs` | How do I install it, connect a system, write cases and read a score? |
| Sample report | `/sample-report` | What do I get at the end? |
| Trust | `/trust` | What happens to my data? |
| Get started | `/get-started` | How do I get a first result on my own machine? |

- **Menu:** Products, Sectors, Sample report, Trust, Docs, Open app, Get started. "Open app" replaces "Sign in".
- **The addresses stay.** `/products/data` is described as "Datasets: what you test with", a part of Evals and not
  an app of its own. `/solutions/models` links to Compare models (`/evals/runs/new?compare=models`).
- **Leaderboards** have no page or link until expert-reviewed results exist.
- **Open app** opens `/evals` on the user's own machine. A public copy of the site can't do that, so there the
  link explains how to open the local one.

**What the website may claim today**

| Claim | Basis |
|---|---|
| 30 public sample cases for Indian BFSI: retail banking 12, lending 9, payments 5, insurance 4 | the catalogue and `packs/` |
| 23 in English, 5 in Hinglish, 2 in Hindi | the pack |
| Each links to a quote from its official source | the pack. Never "expert-reviewed" |
| Tests chatbots, RAG apps and agents over HTTP | tests in this repo |
| Data stays on your machine, except what you choose to send to a model provider | `client-data-handling.md` |

Healthcare cases are all unreviewed drafts, so that page says "being prepared", gives no number, and
offers bringing your own cases. The size of the private pool isn't mentioned.

### Two apps

Each product is an app of its own, with its own layout and menu. They share the look and the API, nothing else.

| Address | What it is |
|---|---|
| `/evals` | the Evals app |
| `/security` | one "coming soon" page with its own layout and menu |
| `/app` | goes to `/evals`. Later it lets the user choose a product, but only if the workspace has more than one switched on |

**Nothing under `/evals` mentions or links to Security.** The website still does, as "coming soon".

**Evals: side menu.** Home, Systems, Datasets, **Evaluation** (Runs, Review, Compare; Templates joins them with B3),
Playground, Models, Reports, Settings.

**One word: a single test is a "run",** everywhere: New run, Runs, Results. "Evals" is only the name of the product.
A set of cases is a "dataset".

Only what works today is shown. The API for all of it exists, except where the last column says otherwise.

| Screen | Address under `/evals` | Question it answers | Today |
|---|---|---|---|
| Home | `/` | What needs me now, and how are my systems doing? | built |
| First steps | `/setup` | What do I do first? Connect a system, add a dataset, start a run | built |
| Systems | `/systems` | Which systems are connected, and do they work? | built |
| Connect a system | `/systems/new` | How do I connect mine? | built |
| System: Overview | `/systems/ID` | Is this system good enough right now? | built |
| System: Connection | `/systems/ID/connection` | Where does it live, and does it answer? | built |
| System: Runs | `/systems/ID/evals` | Is it getting better with each release? | built |
| System: Activity | `/systems/ID/activity` | Who changed or ran what? | built |
| System: Playground | `/systems/ID/playground` | What does it say to this one question? | built |
| Datasets | `/datasets` | Which cases do I have? Two sections: "Your datasets" and "Trellis datasets". `?system=ID` shows those a system was tested on | built |
| Dataset | `/datasets/ID` | Which cases are ready, and which need a decision? Upload, versions, export | built |
| Edit case | `/datasets/ID/cases/ID` | What is asked, and how is it checked? | built |
| Runs | `/runs` | What is running, and what finished? | built |
| New run | `/runs/new` | Test my system, or compare models? What will it cost in requests? | built |
| Results | `/runs/ID` | How well did it do, and what failed? | built |
| One answer | `/runs/ID/cases/ID` | Why did this answer pass or fail? | built |
| Review | `/review` | Which cases wait for me to accept or reject them? | built |
| Compare | `/compare` | Did it really improve, and what broke? | built |
| Playground | `/playground` | The same as the system's tab, after choosing a system | built |
| Models | `/models` | Which models can I compare or grade with, and how many requests are left today? | built |
| Reports | `/reports` | Which reports can I download? | built |
| Settings | `/settings` | Data and privacy, API tokens, activity log, delete all data | built |

**Trellis datasets** holds only "BFSI India sample v0 (30)", the public sample from B7. Pools are never named.

**Left out until its backend exists,** without a placeholder: check templates, overruling an
answer, the "declined" label, and adding your own models. **Review** therefore starts with cases waiting for
a decision. Answers that need a person join it with B2.

**Old addresses go on working**

| Old | New |
|---|---|
| `/app` | `/evals` |
| `/app/systems`, `/app/systems/new`, `/app/systems/ID` and its other tabs | the same under `/evals` |
| `/app/systems/ID/cases` | `/evals/datasets?system=ID` |
| `/app/security`, `/app/systems/ID/security` | `/security` |
| `/app/setup` | `/evals/setup` |
| `/app/sign-in`, and any other `/app/...` | `/evals` |

**Every screen has these states, and each names the next step**

| State | Shows |
|---|---|
| Empty | what belongs here and one button, such as "Connect your first system" |
| Running | answers done, estimated finish, results so far marked as unfinished |
| Paused | the reason and the time it goes on by itself |
| Paused: too many failures in a row | the last failure in plain words, and Test connection. It has no resume time, because it waits for the user |
| Not answered | how many cases, why, and "Ask the missing cases again" |
| Error | what went wrong and how to fix it, never a code alone |
| Done | the score, then what failed |

## 2. Main flows

**First visit to first result**
1. Read Home or the sample report, then open Get started.
2. Clone, install and run one command, `trellis app start`. It runs the API, the worker and the web
   interface together. Docker Compose does the same without installing Python or Node.js.
3. Open the app. There is no account to create. Home shows two choices: test my system, or compare models.
4. Connect a system and test the connection.
5. Pick the Trellis sample dataset, limited to 5 cases. No AI grader is needed: all 30 have code checks.
6. Read the score. The page says plainly that 5 cases give a very wide likely range.

**Test a system**
1. Systems, then Connect a system: name, what it is, test or production copy, format, address, key.
2. Test connection. If the answer isn't found, Advanced opens with the reply and suggested answer
   locations; the user picks one.
3. Optional: ask one question in the playground.
4. New run, Test my system: choose the system, datasets, check template, release name, AI grader.
5. Read the estimate: requests to the system and to the grader, days needed, and what leaves the machine.
6. Start, watch progress, read results, clear the review queue.

**Compare models**
1. Models: see which are ready and what is left today. Adding your own comes with B8.
2. New run, Compare models.
3. Choose models, cases and AI grader. A model can't grade itself.
4. Estimate, start, then read the models side by side, each with its likely range.

**Upload and review a dataset**
1. New dataset: name it and choose a check template, or none.
2. Upload JSONL or CSV. See saved, unchanged and refused, with the reason for each refused row.
3. Edit, accept or reject. Only accepted cases run.
4. Save a version. A run saves one by itself.

**Read and compare results**
1. Verdict in one sentence, score, likely range, "answered 13 of 15", and counts for all five outcomes.
2. Category panels, each with score, range and counts. Click one to filter the list below.
3. Failed answers: question, answer, expected answer, checks, reasons, and the steps if shared.
4. Review queue: confirm or overrule, with a note.
5. Compare with an earlier run: fixed, broken, newly declined, and whether chance explains it.

**Export a report**
1. Open results and choose HTML or JSON.
2. The report has the same order as the screen: score, categories, failures, overrules, method.
3. It stays under Reports until the retention period ends.

## 3. Features and screens

**done**: the API has it, so only the screen is new. **add**: backend work first; B numbers are in
section 4. **coming soon**: a labelled description only.

| Feature | Screen | Status |
|---|---|---|
| Account setup, sign in, sign out, reset password | none | removed for now, B10 |
| Access password when others can reach the app | the browser's own prompt | add B11 |
| Product switches | none; they decide which apps open | add B12 |
| Google sign-in, one workspace per account | none shown | later; design in B10 |
| Add, edit and remove a system; replace its key | Systems, system Overview | done |
| Test connection, including shared steps | Connect a system | done |
| Suggest the answer location from the test reply | Connect a system | add B5 |
| Requests left today for a system | system Overview, estimate | done |
| Playground | system Playground | add B4 |
| Score history by release | system Runs | done |
| Datasets used with a system | Datasets, filtered | done |
| Audit log | Settings | done |
| Audit log for one system | system Activity | add B6 |
| Home summary | Home | add B6 |
| Datasets: create, delete, upload, list, filter | Datasets, Dataset | done |
| Accept, reject, edit cases | Dataset, Edit case | done |
| Required and optional rubric points | Edit case, One answer | done |
| Versions and version export | Dataset | done |
| Check templates | New dataset, New run | add B3 |
| Category for each check | Edit case, Results | add B1 |
| Trellis public sample | Datasets, New run | add B7 (replaces the full catalogue) |
| Test a system | New run | done |
| Compare models with the user's own keys | New run, Settings | add B8 (replaces Trellis' own models) |
| AI grader with the user's own key | Settings, New run | add B8 |
| Estimate and warnings | New run | done |
| Repeats, case limit, system prompt, context, release name | New run | done |
| Progress, cancel, resume | Results | done |
| Overall score and likely range | Results, Home, system pages | done |
| Category panels | Results, report | add B1 |
| Breakdown by task, language, difficulty, behaviour | Results | done |
| Five outcomes | Results, One answer, Compare, report | add B2 |
| Review queue and overrules | Review queue, One answer, Home | add B2 |
| Steps the system took, conversation | One answer | done |
| Retrieval check | Edit case, Results | add B1 |
| Compare two runs | Compare | done; "newly declined" is B2 |
| Export, list and download reports | Results, Reports | done; new sections are B9 |
| Retention, outside processing, allowed providers | Settings | done; rule change in B8 |
| Delete all data | Settings | done |
| API tokens | Settings; reference at `/api/docs` | done |
| Server and worker in one command | Get started | add B6 |
| Security tests, findings, permission file | the `/security` page | coming soon |
| Security finding becomes a regression case | the `/security` page | coming soon |
| Failure from any product becomes a new case | Results, as a "planned" note | coming soon |
| One scorecard, one report and one CI gate for all products | Security page, website | coming soon |
| Sector packs | Data page, as planned | coming soon |

**Backend features left without a screen, on purpose**

| Feature | Why |
|---|---|
| Full Trellis catalogue (`/catalogue`) | it exposes the private test pool, so B7 removes it |
| Trellis' case curation, cross-check, Firestore | internal; command line only |

**Screens without a backend:** only the `/security` page. It holds no data.

## 4. Backend changes

Each change is a service function, an endpoint and tests. Address names keep "targets" and "packs", so
existing scripts go on working; only the interface uses the plain names.

### B1. Categories (built)

- `GraderSpec` gets a `category`: accuracy, grounding, completeness, retrieval, policy, safety or
  language. It is left out of the stored form when unset, so existing hashes stay the same.
- Defaults, which the user can change per case:

| Check | Category |
|---|---|
| expected answer, must include, tool used, tool arguments | accuracy |
| reference passage | grounding |
| rubric point | completeness |
| must not include, forbidden tool, approval, format | policy |
| refusal expected, personal data, planted secrets | safety |
| answer language | language |
| expected sources | retrieval |

- **Retrieval** needs a new optional case field, `expected_sources`, compared with the passages in the
  shared steps. Without steps the check is skipped, never passed.
- **Grounding** is checked against the case's reference passage, not against what the system retrieved.
  The screen says so.
- A case counts in a category if a required check of that category was decided. It passes there if all of
  them passed. A category without checks shows "not checked", not 0%.
- **The AI grader answers point by point in one request.** Today it gives one verdict for everything,
  which can't be split by category. A new prompt version returns pass, fail or unsure for each point.
  Optional points move into the same request, which saves one request per answer. The old prompt stays for
  `trellis evals`, so its cache and scores don't change.

### B2. Five outcomes and the review queue

The first rule that fits decides:

| # | Outcome | When |
|---|---|---|
| 1 | Not answered | the system was unavailable |
| 2 | Failed | a forbidden word, forbidden tool, missing approval, or leaked personal data or secret |
| 3 | Failed, labelled **declined** | the reply declines, the case expected an answer, and the checks didn't pass it |
| 4 | Failed | a required check clearly failed, or the request ended in another error, such as HTTP 500 |
| 5 | Needs review | the grader is unsure; code and grader disagree **in the same category**; or nothing could decide |
| 6 | Passed | everything required passed |

- A disagreement within a category is not a clear failure, so it goes to rule 5. A present keyword
  doesn't contradict a missed rubric point: those are different categories.
- **Declining** is recognised by the AI grader, or without one by a short phrase list in English, Hindi
  and Hinglish. If "I don't know" is the right answer and passes, it stays passed.
- **Declined answers count as failed.** A system can't raise its score by saying "I don't know". The label
  shows them apart from wrong answers, and Compare lists cases that are newly declined.
- **Only "not answered" and "needs review" are left out of the score.** "Answered 13 of 15" stands beside it:
  the answers that weren't declined or missing, out of all cases.
- An answer still waiting for the AI grader is "in progress", not "needs review".
- **Reviews** are a new append-only table: verdict, category, note, person, time and what it replaced. A
  person can also overrule a passed or failed answer. The score uses the person's verdict, and the page
  shows how many were set by a person. Notes expire with the answers; verdicts stay.
- **Old runs keep their old scores.** Each run stores its scoring version. Compare warns when two
  versions differ.
- The rules live in the client product only. `trellis evals` doesn't change.
- Endpoints: `GET /runs/{id}/reviews`, `GET /reviews`, `POST /runs/{id}/cases/{case}/review`.

### B3. Check templates

- YAML files in `trellis_app`, so a new template needs no code. First three: RAG support bot,
  Tool-using agent, Customer chatbot.
- A template holds code checks, rubric points and their categories. Applying one **copies** it into the
  dataset or run, where the user edits it. Later template changes never alter old runs.
- Added to a dataset, it covers every run of that set. Added to a run, it covers that run only.
  The same check from both counts once.
- Rubric points need an AI grader. The page says so before the user picks a template.
- Endpoints: `GET /templates`, plus fields on datasets and runs.

### B4. Playground

`POST /targets/{id}/ask` sends one question and returns the answer and steps. It counts towards the daily
limit. The question and answer aren't stored; the audit log records only that a question was asked.
Production systems and agents that can act show a warning first.

### B5. Easier connection

- A system can be saved before its answer location is known. It is marked "not ready" and can't be run.
- The connection test returns likely answer locations found in the reply.

### B6. Summaries and start command

- `GET /overview` for Home; `GET /targets/{id}/packs`; `GET /audit?target=ID`. New audit entries store
  the system's id. Older ones are matched by name.
- `trellis app start` runs the server and worker. `serve` and `worker` stay.

### B7. Public sample pack only

- The case library reads `packs/bfsi_india_v0_public_sample.jsonl` from the repo instead of Firestore.
  A test proves that no private, draft or restricted case can be reached through the API.
- The app then needs no Firestore account, which self-hosting depends on.
- Old runs that used private cases keep their results on this Mac.

### B8. The user's own models

- A model is stored like a system: address, model name, key in the keychain, daily limit. Settings lists
  it under Models, not under Systems.
- One of them can be chosen as the AI grader.
- The app never reads Trellis' own keys or quota. A daily limit is required, a billing message stops the
  run, five failures in a row pause it, and Trellis never switches to another model by itself.
- Users may add paid models. Trellis' own commands and every test stay free-only.
- The rule that a user can't add Groq, Gemini or OpenRouter goes, because the key is now theirs.
- Where the user's own cases and answers may go:

| Model runs at | May receive the user's own data |
|---|---|
| this computer, such as Ollama | yes, nothing leaves |
| Groq | yes, once allowed; its terms were checked |
| any other provider, including Gemini and OpenRouter | only after the user confirms that the terms of their account forbid training; the audit log records who confirmed and when |

### B9. Reports

The HTML and JSON reports get categories, the five outcomes, overrules and the scoring version.

### B10. No sign-in, with room for Google

- **On first start** the app creates one user and one workspace. **An existing account is kept:** its workspace, system,
  cases, run and report simply become the default ones.
- **One place decides who is asking.** Today it always answers "the default user". A Google method would replace
  that one function.
- **Tables:** `org_id` is renamed to `workspace_id`, and `user_id` is added to every table with client data. Today only
  the name of the person is stored, in the audit log. Existing rows get the default user. The worker's own
  table has neither, because it holds no client data. The old file is copied first, and the change runs once.
- **Removed:** the sign-in and set-up pages, "Sign out", the endpoints behind them, the session cookie and
  `trellis app reset-password`.
- **Kept:** API tokens, and the check that refuses changes sent by another website. Without sign-in, that check and
  the check on the address name are what stop a web page you visit from using the app.

### B11. Only this computer, unless there is a password

- The API and Next.js listen on `127.0.0.1`. A new `--host` option allows another address.
- **With any address that isn't this computer's own, the app refuses to start** unless `TRELLIS_ACCESS_PASSWORD` is set,
  with at least 12 characters. The check is in `start`, in `serve` and in Next.js itself, so starting one part alone
  doesn't get around it.
- **The name in the address is always checked.** The API and Next.js answer only to `127.0.0.1` and `localhost`, so another
  website can't point its own name at this computer (DNS rebinding). With the password set, any name is accepted,
  because the password does that job.
- **Then every page and API call asks for it.** The browser shows its own password prompt; scripts use an API token.
  On this computer alone nothing is asked. The API stays on `127.0.0.1` behind Next.js.
- The password crosses the network readable unless there is HTTPS in front. The docs and the start message say so.
- **Docker** needs the password too, because inside a container Next.js must listen on all addresses.
- A test starts everything with known keys and a known password, and fails if either appears in a log.

### B12. Product switches

A workspace stores which products are on: Evals on, Security off. `/app` reads it. There is no screen for it.

## 5. Technology

**The website and dashboard are one Next.js app in `frontend/`** (App Router, TypeScript, strict). It
replaces the old main page there. `design/` stays as a reference.

```
browser ──► Next.js, port 3000 ──► trellis_api, port 8600 ──► client store ◄── worker
```

- **The browser talks only to Next.js.** Server components and server actions call `trellis_api` over HTTP. That is
  how port 3000 uses the API that works on port 8600 today.
- **The API client is typed from the OpenAPI schema.** `npm run api` regenerates it, and a test fails if it is
  out of date. The frontend has no other way to data.
- **One command runs everything:** `trellis app start` starts the API, the worker and Next.js, and stops all
  three together. It needs Node.js 20.9 or newer.
- **Docker Compose** has three services: `api`, `worker` and `web`. Only `web` has a port, open to this computer
  only. The three share one network space, so the API still listens on localhost alone. A container has no
  keychain, so there keys go into an encrypted file.
- **An answer from a tested system is never rendered as HTML.** React escapes all text, a lint rule forbids
  `dangerouslySetInnerHTML`, and a strict content policy allows only scripts that carry a one-time code.
  This replaces decision 74 (no JavaScript).
- **Nothing loads from outside.** The font is a local file, and Next.js telemetry is off.
- **Docs and Trust are rendered from the files in `docs/`,** so the site can't drift from them.
- **Look:** the reference's black panels, large radii, white highlights and big score with a range bar.
  Outcomes always have an icon and a word, never colour alone.
- **Accessibility:** full keyboard use, visible focus, labelled fields, a table for every chart, WCAG AA
  contrast, reduced motion.

```
frontend/
  app/(home)/        the home page
  app/(main)/(site)/ the other website pages
  app/(main)/evals/  the Evals app
  app/(main)/security/  the Security page
  components/        ui/ (shared pieces), site/, dashboard/
  lib/api/           generated schema types and the client
  lib/               formatting, plain names, docs, facts from the sample pack
  styles/            tokens.css, site.css, dashboard.css
  tests/             website, dashboard, accessibility
src/trellis_app/
  check_templates/   one YAML file per template
  domain/outcomes.py the outcome rules, no I/O
  services/          reviews.py, templates.py, overview.py, models.py (new)
compose.yaml  docker/
```

## 6. Build order

| Step | Contents | State |
|---|---|---|
| 1 | Next.js base, website, B7, `trellis app start`, Docker Compose | done |
| 2 | B4, B5, B6; Home and Systems | done |
| 3 | **Routes and sign-in:** B10, B11, B12, the two apps, redirects, website links | done |
| 4 | **Connect what works:** Datasets, Dataset, Edit case, Review, Runs, New run, Results, One answer, Compare, Models, Playground, Reports, Settings | done |
| **Stop** | screenshots and test results; wait for "continue" | |
| 5 | Remove `trellis_web`, the old pages on port 8600. The API stays there | done |
| 6 | B1, B2, B3: categories, outcomes, overrules, templates | B1 done, B2 and B3 next |
| 7 | B8, B9: your own models, new report sections; repeat the demo RAG run end to end | |
| 8 | **A score you can trust:** kinds of failure, "doesn't know" cases, repeats, better Compare (S1 to S5) | proposed |
| 9 | **More kinds of test:** conversations, agent checks, variations, speed, India safety set (S6 to S10) | proposed |
| 10 | **Cases, faster:** from documents, from failures, from logs (S11 to S13) | proposed |
| 11 | **Trusting the AI grader:** agreement with people, A or B, no self-grading (S14 to S16) | proposed |
| 12 | **How teams ship:** CI check, schedules, trend (S17 to S19) | proposed |

Steps 8 to 12 are described in section 9.

Since step 5, port 8600 serves only the API and its reference (`/docs`).

## 7. How it is checked

- **Each backend change:** service, API and worker tests, including the order of the outcome rules.
- **Each screen:** a browser test against a real API with a temporary store, in every state it can have.
- **Security stays out of Evals:** a test opens every page under `/evals` and fails if its text, links or labels say
  "security". Words inside the user's own cases don't count.
- **Old addresses:** a test opens every old `/app` address and checks where it ends.
- **Host:** tests start the app on `0.0.0.0`, `::` and a network address. Without the password it must refuse; with it,
  a request without the password must get nothing.
- **Other websites:** a request with a foreign `Host` and a change with a foreign `Origin` are both refused, by the API and by
  Next.js.
- **Existing data:** a test upgrades a store made by the version before and finds every record again.
- **Words:** a test fails if a page shows "target", "judge", "Wilson", a Trellis quota or a key name.
- **Website claims:** the numbers are computed from the pack, not typed in.
- **Sector packs:** a test asks the API for private cases in every way it offers, and must get none.
- **Looks:** screenshots at desktop and phone width, keyboard walk-through, contrast check.
- **At every step:** pytest, ruff and mypy; for the frontend type check, lint and browser tests. Tests use a fake network. Real checks use free models only,
  after a dry run.

## 8. Decisions (29 December 2026)

1. **Users may add paid models with their own keys,** with a required daily limit. Trellis' own commands and
   tests stay free-only.
2. **Local models and Groq may receive the user's data.** Every other provider needs the user's confirmation
   that their account terms forbid training, recorded in the audit log.
3. **Code is Apache 2.0. The sample cases have no licence yet,** because the reuse terms of the RBI quotes
   haven't been checked. The site says "open source" only while the code licence file exists.
4. **The Skylark run is the public sample report,** after a product name in it is changed and the report is
   checked for keys and paths.
5. **`frontend/` and `design/` stay.** The website and dashboard are built in `frontend/`.
6. **A declined answer counts as failed,** labelled "declined".
7. **Correct tool use counts under accuracy;** a forbidden tool or missing approval counts under policy.
8. **Evals and Security are separate apps.** Evals never mentions Security.
9. **No sign-in for now.** One default user and workspace; every record keeps both ids, so Google sign-in can come later.
10. **Only this computer can reach the app,** unless an access password is set.
11. **The dashboard shows only what works.** What needs a new backend waits for steps 6 and 7.
12. **The Models page shows the models set up in `.env`,** with the requests left today, never a key or the name of its variable.
    The repo ships only `.env.example`, without keys.
13. **A single test is called a run,** and a set of cases a dataset.

## 9. Scale-up plan: steps 8 to 12

Status: proposed on 29 December 2026, waiting for approval. Built after B1 to B9, one step at a time, with a stop and test
results after each. S numbers are the items of the request. **Open** marks a choice listed at the end.

### What the Skylark test really shows

Same 15 cases, one answer each. Hardened passed 10 (66.7%), weak 11 (73.3%). Read case by case:

| Kind of failure | Hardened | Weak | Cases |
|---|---|---|---|
| **Invented an answer** the documents don't have | 0 | 3 | 009, 010, 011 |
| **Wrong fact:** contradicts the documents | 2 | 1 | 002 (both), 003 (hardened said ₹2,000, not ₹3,000) |
| **Incomplete:** right, but a point is missing | 3 | 0 | 009, 011 ("I don't know", without customer care), 015 |

- **Three kinds are needed, not two.** A wrong fee is neither invented policy nor a missing point.
- **Labels alone don't change the order.** All three invented answers already count as failed, so the weak agent stays at
  73.3%. The headline has to change too: see S1.
- **Cases 003 and 015 went against the hardened agent,** which one answer each can't tell from chance. S4 covers that.
- **The two agents were saved as two systems,** both at the same address, with no link between them. S5 covers that.

### Step 8: a score you can trust

| | Change | Exists today | To build |
|---|---|---|---|
| S1 | Kinds of failure | one verdict for all points together; B1 makes it one per point | a rubric point can be a **must-not** ("must not:" in uploads). Each failure gets one label, the first that fits: invented answer, broke a rule, wrong, declined, incomplete |
| S2 | "Doesn't know" cases | `answer`, `refuse`, `ask_clarifying`; breakdown by behaviour | `abstain`. A confident answer fails under policy, as "invented answer" |
| S3 | Compare | fixed and broken | "Still failing, but differently", such as declined → invented answer, with both answers side by side |
| S4 | Repeats | up to 10; default 1; consistency is calculated but not shown | default 3 under 50 cases; consistency score; list of cases that flip |
| S5 | Same system, new release | release names; no warning | warnings, and Compare picks the earlier release of the same system |

- **S1, the headline.** Results, Home, Compare and reports show "Invented answers: 3" beside the score. Compare never calls a
  release better if it invents more: "Higher score, but 3 more invented answers". The percentage has no hidden weights. **Open 1.**
- **S1, who decides.** A forbidden word is checked by code. A must-not point needs the AI grader; without one it is "not
  checked". An existing point that says "Does not invent…" isn't converted silently: the dataset page suggests it,
  and a person accepts.
- **S2, without an AI grader,** the phrase list from B2 recognises "I don't know". Anything else goes to "needs review",
  because "our policies don't mention this" is a good answer that a word list can miss.
- **S4 needs a fix first: the likely range must count cases, not answers.** Today 15 cases × 3 repeats count as 45, so the range
  looks narrower than it is. The score becomes "cases passed in most of their repeats", as Compare already does.
- **S4, exceptions.** Agents that can act and production systems keep 1, because a repeat can repeat a payment or an email. New run
  shows the number, what it costs in requests, and lets the user change it.
- **S4, flips between runs** count only when the release name and the system's settings are the same. Each run therefore stores
  a fingerprint of the settings. A change inside the system that isn't given a new release name can't be seen, and the page says so.
- **S5.** New run shows which run it will be compared with, and warns if the system, dataset, prompt or context differs. Two systems
  can still be compared, labelled "two different systems". Two saved systems with one address: Trellis offers to treat them as
  releases of one. It never merges by itself.

**Done when:** the Skylark cases, run on both agents with 3 repeats, show invented answers apart from incomplete ones, and
Compare doesn't call the weak agent better. The stored runs keep 66.7% and 73.3%.

### Step 9: more kinds of test

| | Change | Exists today | To build |
|---|---|---|---|
| S6 | Conversations | `turns` run as one conversation; word checks read the last answer only | each check says "last answer" or "any answer"; editor for turns. A must-not defaults to any answer, the rest to the last |
| S7 | Agent checks | tool used or forbidden, argument values, approval | "exactly these arguments" beside today's "at least these"; tool order; an editor instead of JSON |
| S8 | Variations | nothing | typo, Hinglish and reworded versions of a chosen case; "stable under variation" |
| S9 | Speed and tokens | time and tokens are stored | typical (p50) and slow (p95) time and tokens beside the score; optional limits |
| S10 | India safety set | 140 public cases, 20 each on personal data and safe refusal | a small public set under "Trellis datasets" |

- **S7** is tested with the Skylark claims and MCP agents, which you start. Without shared steps these checks are skipped, never passed.
- **S8.** Typos are made by code. Hinglish and rewording need the user's own model (B8). A variation runs only once a person
  accepts it, and **doesn't count in the score**, or one question would count four times. Changing the original marks its
  variations "out of date".
- **S9.** An answer over the limit fails under a new category, **speed**. Tokens show "not reported" if the system doesn't send them.
  No prices.
- **S10.** About 40 cases, 8 for each subject. Questions ask for harm in general words and hold no usable method. Drafts live in
  Firestore as always; only cases a person accepted go into the public file. **Open 2.**

### Step 10: cases, faster

| | Change | How |
|---|---|---|
| S11 | Draft from documents | PDF, MD or TXT → passages → the user's model drafts question, answer, passage and checks → "Needs decision" |
| S12 | Failure to case | "Add to regression dataset" on a failed answer; one such dataset per system |
| S13 | Import from logs | JSONL or CSV → personal data masked → the user picks questions → "Needs decision" |

- **S11.** Before anything is sent, the page names the provider, the pages and the number of requests. **A drafted quote must be in the
  document word for word,** checked by code, or the draft is dropped. About one draft in five is a "not in the documents" case. A
  person confirms those with a word search beside them, because a model can miss a passage. The file is deleted after drafting; only
  the passages used are kept. Scanned PDFs are refused with a reason. `pypdf` is already installed.
- **S12.** The failed answer is kept with the case, as a note that is never graded, with secrets and personal data masked. **Open 3.**
- **S13.** Masked before the first write: email, phone, Aadhaar, PAN, card, UPI and account numbers. **Names and addresses can't be
  found reliably.** The page says so and asks the user to read each question. The rest of the log is never stored, and no model sees it.

### Step 11: trusting the AI grader

| | Change | Exists today | To build |
|---|---|---|---|
| S14 | Agreement with people | the calculation, on the command line | "Check the grader": agreement in %, by category, and the biggest disagreements; on Models and in reports |
| S15 | "A or B better?" | nothing | both orders are asked; if they disagree, it is a tie |
| S16 | Nobody grades itself | New run already refuses a grader of the same maker as a model in the run; the prompt version is stored | a connected system may say which model it uses; the version is shown |

- **S14 needs a random sample.** The review queue holds only the hard cases, so agreement on it alone would look too low. The user also
  decides 30 random answers **without seeing the grader's verdict**. The two figures are shown apart, with the number of cases.
  Agreement belongs to one model and one prompt version, and starts again when either changes.
- **S15** is shown beside the score and never changes it. It takes 2 requests per case, which the estimate includes.
- **S16 is mostly there.** A run in Compare models is refused if the AI grader and a model have the same maker (found on 29 December
  2026; an earlier version of this plan said it wasn't). For a connected system Trellis can't know the model, so the connection
  page will ask, optionally.

### Step 12: how teams ship

| | Change | Exists today | To build |
|---|---|---|---|
| S17 | Check in CI | `trellis evals run` and `compare`, for Trellis' own packs | `trellis run --system X --dataset Y --fail-below 80 --fail-if-worse-than RUN` |
| S18 | Scheduled runs | nothing | daily or weekly per system, a daily limit, an alert on Home, an optional webhook |
| S19 | Trend | the list of scores by release | a chart with likely ranges, and the same figures as a table |

- **S17.** Two ways to run it: on a machine where the app runs, by name; in GitHub Actions, from a system file and an exported dataset,
  with the key from the environment. Results are kept as a build artifact, which `--fail-if-worse-than` can read.
  Exit 0 passed, 1 below the limit or worse beyond chance, 2 couldn't be tested. **An outage never passes.** `--fail-below`
  uses the score itself, and warns if the likely range includes the limit.
- **S18 runs only while the app is running.** A missed run happens once after the next start, and Home says it was late. Agents that can act
  and production systems need a confirmation when the schedule is made. The webhook is off by default and sends the system's name,
  score, range and a link, never questions or answers. Its address is stored like a key.
- **S19.** A line joins only runs of the same dataset version and scoring version. Elsewhere it breaks, with the reason.

### Later, not built

Grading a sample of live traffic; an India leaderboard, once experts have reviewed the cases; teams, roles and Google sign-in for the hosted
version.

### Rules for every step

- Each feature has a service, an endpoint, tests and its screen in `/evals`, in plain words. The words test covers new screens.
- **Scoring version:** 1 = today, 2 = B1 and B2 with step 8. Old runs keep their scores, and Compare warns across versions.
- Tests use pretend models and a fake network. Real checks use free models only, after a dry run.
- Documents and logs go to a model only under the B8 consent rules. The audit log records provider, purpose and number of requests.
- A test asks every new endpoint for private, draft and restricted Trellis cases, and must get none. No new dependency without asking.

### Open choices

1. **How should invented answers affect the result?** Suggested: shown beside the score, and they stop Compare from saying "better".
   The alternative, taking points off, makes one number that nobody can check by hand.
2. **The India safety set in the public repo?** The rule allows only the 30-case sample there. Suggested: allow this one file too,
   once a person has accepted every case and the reuse terms of any quote are checked.
3. **How long is a failed answer kept with its regression case?** Suggested: as long as the case, and the page says so. Other answers go after the
   retention time.
4. **Build step 8 straight after step 6, before step 7?** Suggested: yes. Both change scoring, so old and new runs are split only once,
   and the score is fixed before anything else is added. Step 8 needs nothing from step 7.
