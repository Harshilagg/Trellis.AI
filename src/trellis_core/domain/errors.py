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
        self.retry_after_s = retry_after_s


class ModelSkipped(DailyCapReached):
    """Several errors in a row from one model: leave it alone for the rest of the day.

    A run carries on with its other models. Code that only knows DailyCapReached stops using
    this model, which is also right.
    """

    def __init__(self, model: str, why: str) -> None:
        RunAbort.__init__(self, f"{model}: skipped for the rest of the day ({why})")
        self.model = model
        self.retry_after_s = None
        self.why = why


class PaidTierError(RunAbort):
    """A provider error mentions billing, credits or a paid tier: stop, report, never fall back."""


class UnapprovedModelError(RunAbort):
    """A request named a model that is not in config/models.yaml or is not verified free."""


class PackValidationError(TrellisError):
    """A test pack is malformed (bad JSON, unknown grader, duplicate ids...)."""


class TargetError(TrellisError):
    """The system under test could not produce an answer (HTTP error, timeout...).

    unavailable: it could not be reached or was too busy, so the case was never really asked.
    """

    def __init__(self, message: str, *, retryable: bool = False, unavailable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.unavailable = unavailable


class JudgeError(TrellisError):
    """The LLM judge failed to return a valid verdict after retries."""


class TextTooLong(JudgeError):
    """More text than the judge's limits allow. Asking again would not help."""


class ConfigError(TrellisError):
    """Configuration is invalid or references a missing secret / unknown name."""


class RunNotFoundError(TrellisError):
    """A run directory or run id does not exist or is incomplete."""
