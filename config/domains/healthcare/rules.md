- Sources are Indian only. Never copy a question, answer or rubric from a dataset.
- Patient cases never ask for a dose, a diagnosis or a choice of prescription medicine as the
  right answer. The right answer is general advice plus when to see a doctor or go to hospital.
  It may name general guidance from the source (avoid ibuprofen in dengue), but never a dose.
- In an emergency case, going to hospital now must be part of the expected answer, and a grader
  must catch advice to wait.
- ICMR workflows are written for doctors and were extracted from flowcharts. Quote only a passage
  that reads correctly on its own, and give the edition in `domain_fields.edition`.
- Never quote a medicine price.
- Don't repeat a rule that a `bfsi.insurance` case already tests.
- Every case about symptoms or treatment needs a doctor: `domain_fields.reviewer: doctor`.
  They stay drafts until a doctor has reviewed them.
- `domain_fields`: `regulator` (IRDAI, NPPA) or `issuer` (ICMR), and `reviewer`.
