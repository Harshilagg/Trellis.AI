# Website and apps

All live in [`frontend/`](../frontend): one Next.js project (App Router, strict TypeScript). The website is at `/`,
Evals at `/evals`, and Security, coming soon, at `/security`. Old `/app` addresses lead to the new ones. The plan behind it is in [interface-plan.md](interface-plan.md).

```bash
npm --prefix frontend ci
uv run trellis app start            # everything, at http://127.0.0.1:3000
```

To work on it, run `uv run trellis app serve`, `uv run trellis app worker` and `npm --prefix frontend run dev`
in three terminals.

## Where things are

| Path in `frontend/` | Holds |
|---|---|
| `app/(home)/` | the home page, a copy of the design in `website-design-v4`. It has its own document and `styles/home.css` |
| `app/(main)/(site)/` | the other website pages |
| `app/(main)/evals/` | the Evals app. Nothing in it mentions or links to Security |
| `app/(main)/security/` | the Security app: one page, with its own layout and menu |
| `components/ui`, `site`, `dashboard` | shared pieces, those of the website, and those of the apps |
| `lib/api/` | the typed API client. `schema.d.ts` is generated |
| `lib/names.ts` | the plain names people see for the API's words |
| `lib/site/` | docs from `docs/`, facts from the sample pack, the sample report |
| `styles/` | `tokens.css` (colours, sizes), `ui.css`, `site.css`, `dashboard.css` |
| `proxy.ts`, `lib/access.ts` | who may come in (host name, other websites, access password) and the content policy |
| `instrumentation.ts` | stops Next.js if others could reach it without a password |
| `lib/moved.ts` | where each old `/app` address is now |

## Rules

- **The product has no name yet,** so no page shows one (commands and addresses excepted, and the
  heading "Trellis datasets"). A test checks it.
- **One word for one thing:** a single test is a "run", its questions are a "dataset". A test checks this too.
- **The home page's look comes from the design.** Its text differs only where the design promised something that
  doesn't exist, such as a waitlist. Its examples are made up and labelled as examples.
- **Data comes only from the API.** If something is missing, add a service, an endpoint and a test. Then
  update the client: `uv run python tools/openapi.py && npm --prefix frontend run api`.
- **An answer from a tested system is text.** `dangerouslySetInnerHTML` fails the lint check.
- **Nothing loads from outside,** and inline styles are blocked. Use classes or SVG attributes.
- **The website says only what is true.** Numbers come from the sample pack or the sample report. Docs and
  Trust are the files in `docs/`. What works, is being built or is planned is in `lib/site/features.ts`.
- **To replace the sample report:** `uv run python tools/sample_report.py RUN_ID`, then read the result.

## Checks

```bash
cd frontend
npm run lint && npm run typecheck && npm run format:check
npm test                            # needs Google Chrome; starts its own Trellis with an empty store
SHOTS=/some/folder npm test         # also saves a picture of every page
```

The browser tests check every page for accessibility (axe, WCAG AA), sideways scrolling on a phone, internal
words, requests to other sites and dead links. They also connect pretend systems and start real runs on them. No
model is ever asked.
