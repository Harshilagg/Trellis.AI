# application/

Use cases: what Trellis does. `RunEvaluation`, `GenerateReport`, `CompareRuns`,
`CalibrateJudge`, `ImportDataset`, `ValidatePack`. Each depends only on domain ports passed
in through its constructor, and never imports an adapter, so it can be tested with fakes.
`CachingJudge` is a decorator that combines the `Judge` and `Cache` ports.
