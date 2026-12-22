# cli/

The `trellis` command (Typer). Each command parses arguments, builds a `Container`,
calls one use case and prints the result with Rich (`console.py`). No business logic
lives here; if a command grows beyond "parse, call, print", move logic into `application/`.
Exit codes: 0 ok, 1 regression or invalid pack, 2 configuration/usage error.
