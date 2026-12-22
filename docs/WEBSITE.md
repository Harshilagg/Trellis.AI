# Marketing website

The marketing site lives in [`frontend/`](../frontend). It is a Next.js (App Router, TypeScript strict) rebuild of [`design/reference.html`](../design/reference.html). It is a static export (`out/`) with no backend calls. Where the reference and [`design/DESIGN.md`](../design/DESIGN.md) disagree, the reference wins.

## Run it

```bash
cd frontend
npm install
npx playwright install chromium   # once, for the visual tests
npm run dev                       # http://localhost:3000
npm run build                     # static export to out/
npm run serve                     # serve out/ on http://127.0.0.1:4310
```

Checks:

```bash
npm run lint && npm run typecheck && npm run format:check
npm run build && npm test         # visual + behaviour + a11y (builds are not automatic)
npm run test:visual               # pixel diff against design/reference.html only
```

## Layout

| Path | What it holds |
|---|---|
| `app/layout.tsx` | Fonts through `next/font/google` (Instrument Sans 400–700; Anek Devanagari, Tamil, Bangla, Telugu, Kannada and Malayalam at 500), metadata, global CSS |
| `app/(marketing)/page.tsx` | The page at `/`: the section order from the reference |
| `styles/marketing.css` | The reference CSS, ported verbatim (see below) |
| `components/marketing/*/` | One folder per component: `Nav`, `Bloom`, `Hero`, `Dashboard`, `ScrollBrief`, `ScrollTests`, `WrongSentence`, `LanguageCard`, `AgentReplay`, `Products`, `Questions`, `Planner`, `Footer`, plus `Symbols` (the `#mark` and `#fl` SVG symbols) |
| `content/site-content.ts` | Every string and sample data set. The data literals were sliced from the reference script, so they match it byte for byte |
| `lib/site-config.ts` | `SITE.name`, the only place the product name appears (currently the placeholder `Brandname`) |
| `lib/` | Pure helpers: `shader.ts` (the fragment shader, byte for byte), `dashboard.ts`, `scroll.ts`, `plan.ts` |
| `hooks/` | `useBloom` (WebGL), `useScrollProgress` (sticky pinned sections), `useScrollFrame` (one shared rAF-batched scroll listener), `useReducedMotion` |
| `tests/visual/compare.spec.ts` | Pixel diff against the reference |
| `tests/behaviour/` | Interaction tests with motion on |
| `tests/a11y/` | Lighthouse accessibility, desktop and mobile |

## How faithful it is

**CSS.** The reference's `<style>` blocks are concatenated in order. Only these changed:
- The colour tokens are CSS variables: `--green #173B2D`, `--pink #FF6FA3`, `--white #FFFFFF`, `--soft #5D756B`, `--rule #E3E9E5`, `--wash #F4F7F5`, and `--blush #FFE3ED`, which the reference hard-coded in six places.
- The font stack uses the `next/font` variables.
- The other hand-picked hexes (`#24543f`, `#8fa79b` and the rest) stay literal, as agreed.

**JS.** Each reference function maps to a hook or a component:
- `bloom()` → `useBloom`
- `chart`/`info`/`rail` → `Dashboard`
- `story()` → `ScrollBrief`, `ScrollTests` and `Nav`
- `round()` → `WrongSentence`
- `lang()` → `LanguageCard`
- `sim()` → `AgentReplay`
- `plan`/`res` → `Planner`

Scroll-driven transforms are written to the DOM through refs every frame, as in the reference, rather than through React state.

**Deliberate differences, none visible:**
- The reference's prototyping-host hooks (a search meta tag and hot-reload snapshot calls, no-ops in a browser) are dropped, and were stripped from the in-repo copy of `design/reference.html`.
- Extra accessibility, all keyboard and ARIA only:
  - the pass bar is a focusable `role="slider"` that arrow keys move
  - language tabs have `aria-controls` and `aria-labelledby`
  - the current nav link has `aria-current`
- Indic fonts are not preloaded. They only appear in the language card.

**Reduced motion behaves exactly like the reference.** The reference injects `#brief,#tests{height:100svh}` into `<head>`, but the section styles later in the page override it. So in the reference, and here, the pinned sections keep their full height and simply show their final states. One still Bloom frame is drawn (`T=4`, full opacity).

**Bloom.** The shader is used three times: hero (`#bloom`), `#brief` (`#bloom3`) and `#plan` (`#bloom2`). It pauses off screen via IntersectionObserver. After 12 frames with more than 7 slow ones (over 75 ms), it halves resolution, and the next time it holds still. Like the reference, frames longer than 1.5 s are not counted. So in a software-only WebGL renderer (Playwright's headless shell runs at about 3.5 fps), the flower never drops to half resolution.

## Verification

| Check | How | Result |
|---|---|---|
| Visual parity | Playwright with pixelmatch: the reference (`file://`) against the built page, reduced motion, every canvas masked, limit 0.5% of pixels. Widths 360, 768, 1024, 1180, 1440 and 1920. Each section on its own, the full page, and scroll offsets at 0 and 50% of `#brief` and `#tests` | See the commit log for the latest run |
| Behaviour | Motion on, in installed Chrome (GPU WebGL): dashboard systems, flowers, keyboard, pass-bar drag; scroll story; nav highlight; the three how cards; planner menus, Escape, last-option guard, clipboard text | 11 tests |
| No horizontal scroll at 360px, no console errors | Behaviour suite | ✓ |
| No font layout shift | CLS from `layout-shift` entries < 0.01 | ✓ |
| Lighthouse accessibility ≥ 95 | Desktop and mobile | ✓ |

The visual suite runs in Playwright's Chromium. The behaviour and a11y suites use installed Google Chrome (`channel: 'chrome'`), because the three animated canvases need a GPU to keep the page responsive. Never loosen the 0.5% limit. Fix the page instead.

## Still to do

- [ ] **Product name.** Replace `SITE.name = 'Brandname'` in `lib/site-config.ts`.
- [ ] **"Plan an eval" destination.** The CTAs scroll to `#plan`, and Copy plan only copies text. A contact, booking or backend target is still undecided (from DESIGN.md).
- [ ] **Align the copy with what Trellis Evals actually does.** Agreed: build an exact copy first, then make one separate commit with approved string changes. Apply each change in `content/site-content.ts` and as the same substitution on the reference copy used by the visual test, so the limit never loosens. Candidates:
  - FAQ "Which languages do you cover?", the planner's 9 languages and the 8 language tabs. The engine currently checks Hindi and Hinglish only (`language_is`, `indic_language`).
  - Products "Agent environments: Later". There is already a `tool_use` category and a τ-bench importer (first turn only).
  - Possible additions that are true today: 10 test categories, a 140-case BFSI pack, 12 grader types, an LLM judge with kappa calibration, CI regression checks, JSON, Markdown and HTML reports. No invented customers or figures.
- [ ] **Native-speaker review** of the language card examples (from DESIGN.md).
- [ ] **Confirm** the FAQ answers and the stage labels "Available first", "Next" and "Later" (from DESIGN.md).
- [ ] **Social and SEO metadata:** Open Graph image and canonical URL, once there is a name and a domain.
- [ ] **CI:** run `lint`, `typecheck`, `build` and the Playwright projects in GitHub Actions. The behaviour and a11y projects need Chrome installed on the runner.
