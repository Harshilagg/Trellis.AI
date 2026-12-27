"""Explicit error types so callers can handle failures by kind, not by message."""

from trellis_core.errors import DatasetImportError, TrellisError

__all__ = [
    "ConfigError",
    "DatasetImportError",
    "JudgeError",
    "PackValidationError",
    "RunNotFoundError",
    "TargetError",
    "TrellisError",
]


class PackValidationError(TrellisError):
    """A test pack is malformed (bad JSON, unknown grader, duplicate ids...)."""


class TargetError(TrellisError):
    """The system under test could not produce an answer (HTTP error, timeout...)."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class JudgeError(TrellisError):
    """The LLM judge failed to return a valid verdict after retries."""


class ConfigError(TrellisError):
    """Configuration is invalid or references a missing secret / unknown name."""


class RunNotFoundError(TrellisError):
    """A run directory or run id does not exist or is incomplete."""
