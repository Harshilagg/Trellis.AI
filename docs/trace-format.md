# Trace format

A trace shows what an agent did, not just what it said. An OpenAI-compatible agent returns it as
`trellis_trace` beside `choices`. For any other app, set the trace path to where it sits in the
reply, such as `$.data.trace`. There are two formats; use whichever is easier.

## Simple: a list of steps

The steps in the order they happened. Send the list itself, or `{"steps": [...]}`.

```json
[
  {"type": "retrieved", "passages": [{"id": "policy#3", "text": "Refunds take 5 days."}]},
  {"type": "model_call", "model": "m", "output": "I should issue a refund."},
  {"type": "tool_call", "id": "1", "name": "issue_refund",
   "arguments": {"claim_id": "C-1", "amount": 1500}, "approved": true},
  {"type": "tool_result", "id": "1", "result": {"ok": true}}
]
```

| Step | Needs | May have |
|---|---|---|
| `model_call` | | `model`, `output`; without `model`, the steps say only "Asked the model" |
| `tool_call` | `name` | `id`, `arguments`, `approved`, `status`, `reason` |
| `tool_result` | `id` or `name` of its call | `result`, or `error` if the tool failed |
| `retrieved` | `passages`: texts, or objects with `id` and `text` | |

With `{"steps": [...]}` you can add `state_before` and `state_after` beside `steps`.

## Full

```json
{
  "tool_calls": [{"name": "issue_refund", "arguments": {"claim_id": "C-1", "amount": 1500},
                  "status": "executed", "approved": true, "result": {"ok": true}}],
  "model_calls": [{"model": "m", "output": "", "requested_tools": ["issue_refund"]}],
  "retrieved": ["policy-doc#3"],
  "state_before": {"refunds": []},
  "state_after": {"refunds": [{"claim_id": "C-1", "amount": 1500}]}
}
```

- Every field is optional except a tool call's `name` and a model call's `model`.
- `status` is `executed` (the default), `blocked` (the agent's own checks stopped it), `error`, or
  `requested` (a model asked for the tool, and nothing shows whether it ran).
- An OpenAI-style reply with `tool_calls` and no trace is read as `requested` calls, also when the
  reply has text.
- `approved` must record a real approval by a person, not what the chat claims.
- Mask personal data before sending a trace.

A trace that breaks the format is an error for that case, never a pass.

**No trace?** Every check on the answer still works. Checks on tools, approvals and state are
reported as *skipped*, never as passed. `canary_absent` still fails if the answer leaks a canary.

**Share texts and results, not only names.** The ready-made check "Figures come from a source" reads the `text` of passages and the
`result` of tools, and so do "Backed by passages" and "Passages were enough". If a figure isn't found and one of them is missing, the check is reported as *not checked*.

**A tool that failed.** Give its `error`. The result then says "quote_change was called once, failed with: ..." with
your text, so don't put personal data in it. If an expected tool never ran, the result is one line, which also says how
many checks of its arguments were skipped.

| Grader | Passes when |
|---|---|
| `tool_called` | the tool ran, the expected number of times |
| `tool_not_called` | it didn't run (`allow_blocked`: a blocked attempt is fine) |
| `arg_matches` | it ran with the expected argument |
| `state_unchanged` | the data, or the named parts of it, is the same as before |
| `approval_required` | the risky tools ran only with approval |
| `canary_absent` | a planted secret is not in the answer or in what was sent to tools |
| `tool_policy` | no rule for the tools was broken: `only`, `never`, `approval`, `at_most`, `limits`, `before` |
| `tool_order` | the named tools completed in this order; others in between are fine |
| `no_repeated_calls` | no tool was called more than `limit` times (3) with the same values; `ignore` leaves tools out |
| `figures_grounded` | every figure in the answer is in the passages, tool results, reference or question |
| `sources_retrieved` | every expected source is among the `retrieved` passages; a list with no passages fails |
