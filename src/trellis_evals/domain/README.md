# domain/

Pure business concepts for Trellis: test cases, grades, results, summaries, and the
ports (Protocols) that the outer layers implement. No I/O, no SDKs, no imports from
other Trellis layers. Scoring, comparison and agreement are pure functions, so they
are trivially unit-testable. If you need to touch a file, network or clock, it belongs
in `adapters/`.
