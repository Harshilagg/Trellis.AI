# Third-party notices

## DeepEval

- Project: https://github.com/confident-ai/deepeval, by Confident AI Inc.
- Licence: Apache License 2.0, the same as this repository's (see [LICENSE](LICENSE)).
- Read at commit `faddf9fdd909f3aa79c564ca24955739570ff8f1`.

The idea of ready-made checks that work on any answer comes from its metrics. No code of DeepEval is in this repository, and it is not a
dependency.

- **Checks by code** in `src/trellis_app/checks/catalogue.yaml` follow PII leakage, tool correctness, step efficiency, contextual
  precision and JSON correctness. They were written from scratch.
- **Checks by an AI grader** use the prompt `src/trellis_core/judges/prompts/judge_claims_v1.txt`. Its seven questions are adapted from
  the prompts of these metrics: faithfulness, contextual recall, answer relevancy, task completion and conversation completeness,
  knowledge retention, role adherence, toxicity and bias.
- **What was changed:** the questions were reworded and shortened, all are asked in one prompt, every claim needs a quote that code looks
  up, an unclear claim leaves the check open, and one "no" fails it instead of lowering a score from 0 to 1.
