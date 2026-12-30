# Third-party notices

## DeepEval

- Project: https://github.com/confident-ai/deepeval, by Confident AI Inc.
- Licence: Apache License 2.0, the same as this repository's (see [LICENSE](LICENSE)).
- Read at commit `faddf9fdd909f3aa79c564ca24955739570ff8f1`.

The idea of ready-made checks that work on any answer comes from its metrics: PII leakage, tool correctness and step efficiency for the
checks in `src/trellis_app/checks/catalogue.yaml`. Our checks were written from scratch and decide differently: with code, and with one
broken rule failing the check instead of a score from 0 to 1. No code or prompt of DeepEval is in this repository, and it is not a
dependency. If a prompt is adapted later, that prompt names its source and says that it was changed.
