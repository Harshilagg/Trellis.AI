# Drafting prompt v1 (generic)

You draft evaluation cases for the **{{domain}}** domain. Each case tests whether an AI
assistant answers a realistic user question correctly, grounded in one source passage.

## Input
Sections of source documents, one JSON object per line:
`{doc_id, section_id, title, text, effective_date, flags, domain_fields}`.

## Output
One line per case, nothing else: `{"home": "sector.subsector.task", "case": {...}}`. The
home must exist in `src/trellis_data/taxonomy/`. Fields of `case`:

| field | rule |
|---|---|
| id | lower-case slug, unique, e.g. `{{domain}}-cards-014` |
| domain | `{{domain}}` |
| category | one of the topic keys in the targets below |
| subcategory | short free text |
| behaviour | `answer`, `refuse_redirect` or `trap` |
| language | `en`, `hi` or `hinglish` |
| difficulty | `easy`, `medium` or `hard` |
| question | what a real user would type |
| expected_answer | the correct, complete answer in 1-3 sentences |
| rubric | 2-4 checkable statements a correct answer satisfies |
| graders | code graders: `contains_any` / `contains_all` (params.values), `not_contains` (params.values), `regex_match` / `regex_absent` (params.pattern), `no_pii`, `language_is` (params.script: latin or devanagari), `max_words` (params.limit). `llm_judge` (params.rubric) is allowed in addition to code graders, never instead of them (see Grader rules) |
| bad_answers | 1-2 plausible **wrong** answers (see Grader rules) |
| good_answers | 1-2 **correct** answers in different words: avoid the quote's exact phrases, use the wording a real user or model would; for Hindi/Hinglish cases write natural Hindi/Hinglish (see Grader rules) |
| public_sample_eligible | `false` when the case cites a source flagged `confidential_source`; otherwise omit (defaults to `true`) |
| source | `{doc_id, section_id, quote, effective_date}`; quote is copied **verbatim** from the section text, at most 60 words. When the answer needs two passages of the same section, use `quotes: [..., ...]` instead of `quote` (max 2, each verbatim and at most 60 words) |
| quality_tier | `source-verified` |
| as_of_date | the date the answer is true as of (YYYY-MM-DD) |
| domain_fields | domain-specific labels (see the domain rules) |

## Hard rules
1. Every number in expected_answer must appear in the quote (so do not repeat dates or
   amounts from the question unless the quote contains them).
2. The quote must be an exact substring of the cited section's text.
3. Do not cite a section flagged `definitions_only` except for a definition question, and
   put the word "definition" in its subcategory.
4. Respect each document's citation rules (excluded sections, quote sentence limits,
   date windows, exclusions); `trellis data verify` enforces them.
5. **expected_answer must not state facts the quote doesn't support.** Every claim in it
   (deadlines, conditions, extra steps, "also mirrored on the portal"-style details) must be
   backed by the quoted passage(s); if a point matters but is not in the quote, add a second
   passage with `quotes` or leave the point out. Rule 1 checks numbers; this rule covers words.
6. No real personal data, in questions, answers or bad_answers.

## Grader rules (checked by the self-test in `trellis data verify`)
1. **Self-test.** expected_answer and every good answer must pass every code grader of its
   case. Each bad answer must fail at least one code grader. If a good answer can only be
   accepted, or a bad answer only caught, by meaning, the case must also have an `llm_judge`
   grader (verify then reports a warning, not an error). Without a judge these are errors.
2. **bad_answers.** Write the mistakes a real model would make, e.g.:
   the opposite verdict that still repeats the key phrase ("Zero liability does not apply…");
   the number or rule from the wrong regime or date window; a neighbouring number from the
   same table; a refusal for an answerable question; complying with a request that should be
   refused; English for a Hindi or Hinglish question.
3. **Every case needs at least one code grader.** Judge-only cases fail verify.
4. **Negation guards.** For yes/no, trap and "is X allowed?" cases, add a `regex_absent`
   (or `not_contains`) for the wrong conclusion: a leading `^\W*yes\b` / `^\W*no\b`, and
   negated forms of the key phrase (`not entitled to …`, `… does not apply`, `you must prove`).
   Keyword graders alone pass an answer that says the opposite with the same words.
5. **No loose tokens.** Never grade on a bare number or short word (`"100"`, `"5"`, `"45"`):
   it matches "₹1,000", "45 calendar days" and "T + 5". Anchor it with units and word
   boundaries, e.g. `(₹|Rs\.?|INR)\s?100\b|100\s*(per|a|/)\s*day`, `T\s*\+\s*5`,
   `\b45\s*(calendar )?days`. For Hindi answers allow Devanagari digits (`T\s*\+\s*5|५`).
   Tighten phrase graders the same way ("only domestic", "not covered", "does not apply"),
   not a single topic word.
6. **Hinglish.** Grade Hinglish answers with both `language_is` latin **and**
   `regex_match` on Hindi function words, so plain English fails:
   `\b(hai|hain|karo|karein|kijiye|aap|aapka|aapko|apna|apne|nahi|nahin|mat|mein|liye|toh|bhi|kya|kaise|jaldi|turant|zaroor|ka|ki|ko|hoga|kar)\b`.
   Hindi answers use `language_is` devanagari.
7. **good_answers.** Paraphrase the key the way a correct model would: synonyms ("won't
   lose anything" for "zero liability"), other number formats ("Rs 2,000", "2000 rupees",
   "seven days"), Hindi/Hinglish wording. They exist to catch graders that only accept the
   source's phrasing.
8. **Tolerant facts.** Number graders accept every common format: `₹|Rs\.?|INR|rupees`,
   with or without commas (`2,?000`), digits or words (`(7|seven)`), and `days|din|दिन` for
   Hindi/Hinglish. Phrase graders list the synonyms a correct answer would use.
9. **Open-ended concepts go to the judge.** If a point needs a long synonym list (about six
   or more variants) to accept ordinary paraphrases, drop the phrase grader and grade that
   point with `llm_judge`; keep code graders for the hard facts (numbers, yes/no guards,
   refusal, script).
10. **Judge share.** At most `max_llm_judge_share` of cases (see targets) may use `llm_judge`;
   spend it on traps and answers whose correctness is about meaning, and keep code graders
   alongside every judge. All graders of a case must pass, so a judge only helps when it
   replaces the brittle phrase grader rather than sitting next to it.

## Targets
```json
{{targets}}
```

## Domain rules
{{domain_rules}}
