"""Error base shared by all Trellis packages."""


class TrellisError(Exception):
    """Base class for every error raised deliberately by Trellis."""


class DatasetImportError(TrellisError):
    """A public dataset could not be fetched or mapped into test cases."""


class RunAbort(TrellisError):
    """Stops a whole run immediately (never retried, never caught by grader boundaries)."""

    run_id: str | None = None  # filled in by the runner so the CLI can print a resume hint


class DailyCapReached(RunAbort):
    """A model's or provider's daily request budget is used up; resume on a later run."""

    def __init__(self, model: str, retry_after_s: float | None = None, why: str = "") -> None:
        wait = f"; frees up in ~{retry_after_s / 60:.0f} min" if retry_after_s else ""
        reason = f" ({why})" if why else ""
        super().__init__(f"{model}: daily request cap reached{reason}{wait}")
        self.model = model


class PaidTierError(RunAbort):
    """A provider error mentions billing, credits or a paid tier: stop, report, never fall back."""


class UnapprovedModelError(RunAbort):
    """A request named a model that is not in config/models.yaml or is not verified free."""
