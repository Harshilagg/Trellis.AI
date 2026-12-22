# adapters/importers/

Turn public datasets into Trellis test cases. Each module has a pure `to_case(row)` mapper
(unit-tested offline) and a `build()` that composes it with a Hugging Face loader inside
`SamplingImporter`. Every case records source, license and citation in its metadata.
Requires the optional extra: `pip install 'trellis-evals[importers]'`.
