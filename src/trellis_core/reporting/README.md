# adapters/reporting/

Reporters implementing the `Reporter` port. Each one turns a `RunReport` into a single
file's content (no I/O): `summary.json` for machines, `report.md` for PRs and terminals,
`report.html` for people. `_view.py` holds the formatting shared by Markdown and HTML.
To add a format, write a class with `render()` and add it to `BUILTIN_REPORTERS`.
