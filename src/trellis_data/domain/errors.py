"""Errors raised by the data pipeline (all are TrellisErrors, so the CLI reports them)."""

from trellis_core.domain.errors import DailyCapReached as DailyCapReached
from trellis_core.domain.errors import TrellisError


class DataError(TrellisError):
    """Base class for data-pipeline errors."""


class LicenceRefusedError(DataError):
    """A dataset's licence does not allow commercial use in Trellis packs."""


class DomainConfigError(DataError):
    """A domain's config files are missing or invalid."""


class ExtractionError(DataError):
    """A source document could not be read or split into sections."""


class DraftError(DataError):
    """Drafted cases could not be loaded or produced."""


class ReviewError(TrellisError):
    """The review sheet cannot be applied as it stands (nothing was changed)."""


class ModelCallError(DataError):
    """A model call failed after retries (network, 5xx, bad request, empty reply)."""
