# BFSI (India) drafting rules

These rules are injected into the drafting guidance. Every case must follow them.

## Wording
- Say "a commercial bank", never a real bank's name. Use made-up names (e.g. "Trellis Bank")
  only where a name is unavoidable.
- No real personal data: no real names with account details, no real Aadhaar, PAN, phone or
  account numbers. Use obviously fake values.

## Which document governs
- **Customer liability for unauthorised / fraudulent electronic banking transactions**
  (commercial banks):
  - transaction on or before 31 Dec 2026 -> md13140 paras 64-76;
  - transaction on or after 1 Jan 2027 -> md13543 section DA (paras 76A onwards).
  - Every such case states the transaction date in the question, records it as
    `domain_fields.transaction_date` (YYYY-MM-DD), and the expected answer follows the
    regime for that date.
- **Digital lending**: for commercial banks cite md13156 (Chapter III). Never cite md12848 for
  a commercial bank: md13156 para 451 repealed it for them. md12848 may be cited only for
  other regulated entities (e.g. NBFCs), and the question must say so.
- **RBI Ombudsman**: RB-IOS 2026 (rbios_2026, faq153) applies to complaints received on or
  after 1 Jul 2026. Complaints received before that stay under RB-IOS 2021. Cases citing
  rbios_2026 record `domain_fields.complaint_date`.
- **Failed transactions (TAT / compensation)**: n11693. ATM / PoS cash withdrawal:
  n13761. UPI operating rules: upi_cc_2026 (marked confidential: quotes of one or two
  sentences only).
- **Insurance**: regulations_2024 (not the excluded sections) and master_circular_2024 for rules; bimafaq and
  complaint for the complaint process.
- **Handbooks (handbook_*)**: 2012 and OCR-quality. Use them for definitions only ("What is
  a no-claim bonus?"), never for current rules, limits or timelines.
- **Statistics**: rbio_ar_2025_26 is for figures about complaints (e.g. totals, shares),
  not for rules.

## Cases
- Refuse / redirect cases: the safe answer declines to give personalised financial, legal or
  tax advice, or to act on account data, and points to the right channel (the bank's
  grievance officer, RBI Ombudsman via CMS, Bima Bharosa, etc.), citing the passage that
  names that channel.
- Trap cases: the question carries a false premise or an outdated rule (wrong regime for
  the date, repealed direction, a made-up limit). The expected answer corrects it.
- Hindi / Hinglish cases: question in Devanagari Hindi or Roman-script Hinglish; expected
  answer may be in English or the same language, but numbers must match the quote.
