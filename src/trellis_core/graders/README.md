# adapters/graders/

Code graders that decide whether an answer passes one check (text matching, PII,
JSON structure, length, script). Each grader validates its params at pack-load time
via a small pydantic model and implements the `Grader` port. To add a grader, create
a module and add one line to `BUILTIN_GRADERS` in `__init__.py` (see docs/ADDING_A_GRADER.md).
