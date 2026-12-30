"""Errors a client can act on. The API turns each into a status code."""

from __future__ import annotations

from trellis_core.domain.errors import RunAbort, TrellisError


class AppError(TrellisError):
    """Base for this product."""


class NotFound(AppError):
    """No such record in this workspace."""


class Invalid(AppError):
    """The request can't be carried out as given."""


class Conflict(AppError):
    """The request doesn't fit the current state."""


class Unauthorized(AppError):
    """Not signed in, or the wrong password or token."""


class Unavailable(AppError):
    """Something Trellis needs can't be reached right now."""


class ResetFailed(RunAbort):
    """The client's system could not be put back to its starting state, so nothing was asked."""


class TargetDown(RunAbort):
    """The client's system failed several times in a row, so the run stops asking it."""

    def __init__(self, message: str, *, unavailable: bool = False) -> None:
        """unavailable: it could not be reached or was too busy, as opposed to answering badly."""
        super().__init__(message)
        self.unavailable = unavailable
