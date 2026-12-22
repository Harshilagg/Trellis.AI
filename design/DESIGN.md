# Design brief: AI evaluation website

`reference.html` is the finished design and the source of truth. It is one self-contained page (HTML, CSS, JavaScript). Open it in a browser first. Where this brief and the page disagree, the page wins.

The product has no final name. Do not add one. Keep the name, once chosen, in a single config value.

## Rules
- Three colours only: green, pink, white. Every other shade is a tint of these.
- Pink marks a failure or the flower. Never use it for ordinary buttons.
- The flower is the one decorative idea. Do not add gradients, icons or illustrations.
- Sentence case everywhere. No all-caps labels, no eyebrow text above headings.
- Example data stays labelled as example data. Do not invent customers, statistics or testimonials.

## Tokens
| Token | Value | Use |
|---|---|---|
| green | #173B2D | text, primary buttons, dark panels |
| pink | #FF6FA3 | flowers, failures |
| white | #FFFFFF | page background |
| soft | #5D756B | secondary text |
| rule | #E3E9E5 | thin lines |
| wash | #F4F7F5 | quiet cards |
| blush | #FFE3ED | failed state, language card |

- Type: Instrument Sans (400 to 700). Indian scripts: Anek Devanagari, Tamil, Bangla, Telugu, Kannada, Malayalam (500).
- Headings: weight 500, letter-spacing -0.045em, line-height about 1.
- Buttons are full pills. Cards 24px radius, dashboard 22px.

## Page order
1. Floating menu pill, sticky, highlights the current section
2. Hero: text left, dashboard right at 1180px and wider; stacked below that
3. `#brief`, pinned: a question lights up word by word, then the answer card grows to full screen
4. `#tests`, pinned: a stack spreads into twelve cards, then the failed one enlarges
5. `#how`: three cards (wrong sentence, language, agent replay)
6. `#products`: four flowers, open to bud
7. `#questions`: accordion
8. `#plan`: fill-in-the-sentence planner
9. Footer

## Suggested components
Nav, Bloom (WebGL flower), Dashboard, ScrollBrief, ScrollTests, WrongSentence, LanguageCard, AgentReplay, Products, Questions, Planner, Footer.
Keep all sample content in one data file.

## Behaviour to preserve
- Bloom is a fragment shader used three times (hero, brief, planner). Port the shader as it is. It pauses off screen, halves its resolution on slow devices, then holds still.
- Pinned sections use `position: sticky` and scroll progress. No scroll-jacking library is needed.
- Dashboard: drag the pass bar, select any leaf or flower, switch system, step to the next failure.
- With `prefers-reduced-motion`, nothing animates and the pinned sections show their final state.
- Works from 360px wide with no sideways scroll. Keyboard focus stays visible.

## Still to do
- "Plan an eval" only copies a plan. It needs a contact email, booking link or form backend.
- A native speaker should review the Indian-language lines.
- Confirm the answers in the questions section, and the labels "Available first", "Next" and "Later".
