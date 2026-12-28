"""Target keys in the operating system's keychain (macOS Keychain on this Mac)."""

from __future__ import annotations

from trellis_app.domain.errors import Unavailable

SERVICE = "trellis-app"


class KeychainSecrets:
    """SecretStore over `keyring`."""

    def _call(self, name: str, *args: str) -> str | None:
        try:
            import keyring

            result = getattr(keyring, name)(SERVICE, *args)
        except Exception as exc:  # each backend has its own errors; never repeat their text
            raise Unavailable(f"the system keychain refused ({type(exc).__name__})") from None
        return result if isinstance(result, str) else None

    def put(self, org_id: str, target_id: str, key: str) -> None:
        """See the port."""
        self._call("set_password", f"{org_id}/{target_id}", key)

    def get(self, org_id: str, target_id: str) -> str | None:
        """See the port."""
        return self._call("get_password", f"{org_id}/{target_id}")

    def delete(self, org_id: str, target_id: str) -> None:
        """See the port."""
        if self.get(org_id, target_id) is not None:
            self._call("delete_password", f"{org_id}/{target_id}")


class MemorySecrets:
    """SecretStore for tests: nothing leaves the process."""

    def __init__(self) -> None:
        self._keys: dict[tuple[str, str], str] = {}

    def put(self, org_id: str, target_id: str, key: str) -> None:
        """See the port."""
        self._keys[(org_id, target_id)] = key

    def get(self, org_id: str, target_id: str) -> str | None:
        """See the port."""
        return self._keys.get((org_id, target_id))

    def delete(self, org_id: str, target_id: str) -> None:
        """See the port."""
        self._keys.pop((org_id, target_id), None)
