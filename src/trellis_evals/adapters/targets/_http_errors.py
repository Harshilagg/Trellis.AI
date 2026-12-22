"""Map httpx failures to TargetError, marking which ones are worth retrying."""

from __future__ import annotations

import httpx

from trellis_evals.domain.errors import TargetError

RETRYABLE_STATUS = frozenset({408, 409, 425, 429, 500, 502, 503, 504})


def raise_for_status(response: httpx.Response, target_name: str) -> None:
    """Raise TargetError for non-2xx responses (body truncated; never includes headers)."""
    if response.is_success:
        return
    snippet = response.text[:200]
    raise TargetError(
        f"{target_name}: HTTP {response.status_code}: {snippet}",
        retryable=response.status_code in RETRYABLE_STATUS,
    )


def transport_error(exc: httpx.HTTPError, target_name: str) -> TargetError:
    """Wrap a network-level failure (timeouts, connection resets) as a retryable error."""
    return TargetError(f"{target_name}: {type(exc).__name__}: {exc}", retryable=True)
