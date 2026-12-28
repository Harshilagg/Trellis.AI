# adapters/judges/

LLM judges implementing the `Judge` port. The prompt is a versioned file in `prompts/`
(change the wording = add a new version, never edit in place, because the version is part
of the cache key). The judge reaches the model through a `Target`, so it reuses HTTP,
retry and timeout handling; it only adds the prompt and strict JSON parsing.
