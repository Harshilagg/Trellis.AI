# Adding a target

A target is a system under test. It takes a `TargetRequest` and returns a
`TargetResponse`, or raises `TargetError`. That is the whole `Target` port.

## Do you need a new target type?

Usually not. (Clients add their system through the app instead, with no config file: see
`POST /api/v1/targets` in `trellis app serve`.)

- **Any OpenAI-compatible API** (OpenAI, Azure OpenAI via a gateway, vLLM, Ollama,
  LiteLLM, Together, Groq…): use `type: openai_compatible`.
- **A client's own app with a JSON endpoint**: use `type: http_app` with a body template
  and an answer path:

```yaml
targets:
  bank-bot:
    type: http_app
    url: https://bot.example-bank.in/api/chat
    body_template: {"query": "{{input}}", "docs": "{{context}}", "session": "{{case_id}}"}
    answer_path: $.data.reply
    headers_env: {Authorization: BANKBOT_TOKEN}   # header value read from env var
```

Placeholders: `{{input}}` (last user turn), `{{context}}` (list of passages),
`{{messages}}` (OpenAI-style list), `{{system}}`, `{{case_id}}`, `{{metadata}}` (only the keys
listed in `metadata_keys`), `{{history}}` (the earlier messages of a conversation) and
`{{session_id}}` (a new id for each case). A case with `follow_ups` needs one of the last two, or
`{{messages}}`. `method` may be `GET`: the template's fields then go in the address.

If the app is an agent, it can also return a trace of its tool calls: see
[Trace format](trace-format.md). `openai_compatible` reads it from
`trellis_trace`; for `http_app`, set `trace_path`.

## Writing a new type (e.g. a gRPC or WebSocket bot)

1. Create `src/trellis_core/targets/<name>.py` with:
   - a class that has a `name` property and `async def send(request) -> TargetResponse`.
     Raise `TargetError(msg, retryable=True)` for transient failures (timeouts, 429,
     5xx) and `retryable=False` for permanent ones (400, 401).
   - a `<Name>Settings(TargetSettings)` pydantic model for its config block. Secrets go in
     `*_env` fields, read with `secret_from_env`.
   - a `build_<name>(name, raw_settings, deps) -> Target` function. `deps` provides a
     shared `httpx.AsyncClient` and the environment mapping.
2. Add one line to `BUILTIN_TARGETS` in `trellis_core/targets/__init__.py`:
   `("grpc_app", build_grpc_app),`
3. Add a builder to `BUILDERS` in `tests/contracts/test_target_contract.py` (a healthy and
   a failing instance), plus unit tests for request/response mapping. Use
   `httpx.MockTransport` for HTTP; tests must not touch the network.

You don't need to handle retries, timeouts, latency or cost: the container wraps every
target in `RetryingTarget`, `CaseExecutor` measures latency, and cost comes from the
`prices` table in config. Report `usage` if the system returns token counts; otherwise
Trellis estimates them.
