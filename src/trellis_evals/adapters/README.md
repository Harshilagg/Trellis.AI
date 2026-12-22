# adapters/

Concrete implementations of the domain ports. All I/O lives here: HTTP, files, SQLite,
templates, Hugging Face. Each subpackage has a `BUILTIN_*` list; adding a capability
means one new module plus one line in that list. Only `container.py` picks which adapter
is used.
