# adapters/targets/

Implementations of the `Target` port: systems under test. `OpenAICompatibleTarget` calls
any chat-completions API; `HttpAppTarget` calls a client's own app via a JSON template;
`MockTarget` is offline and deterministic. `RetryingTarget` wraps any of them with
timeouts and backoff. Cost and token counting live in `cost.py`, separate from targets.
