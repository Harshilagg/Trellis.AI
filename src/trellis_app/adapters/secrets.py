"""Target keys: in the operating system's keychain, or in an encrypted file without one."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from trellis_app.domain.errors import Unavailable
from trellis_core.domain.errors import ConfigError

SERVICE = "trellis-app"
MIN_SECRET = 32


class KeychainSecrets:
    """SecretStore over `keyring`."""

    def _call(self, name: str, *args: str) -> str | None:
        try:
            import keyring

            result = getattr(keyring, name)(SERVICE, *args)
        except Exception as exc:  # each backend has its own errors; never repeat their text
            raise Unavailable(f"the system keychain refused ({type(exc).__name__})") from None
        return result if isinstance(result, str) else None

    def put(self, workspace_id: str, target_id: str, key: str) -> None:
        """See the port."""
        self._call("set_password", f"{workspace_id}/{target_id}", key)

    def get(self, workspace_id: str, target_id: str) -> str | None:
        """See the port."""
        return self._call("get_password", f"{workspace_id}/{target_id}")

    def delete(self, workspace_id: str, target_id: str) -> None:
        """See the port."""
        if self.get(workspace_id, target_id) is not None:
            self._call("delete_password", f"{workspace_id}/{target_id}")


class EncryptedFileSecrets:
    """SecretStore for a container, which has no keychain.

    The file is useless without the secret, which comes from the environment.
    """

    def __init__(self, path: Path, secret: str) -> None:
        if len(secret) < MIN_SECRET:
            raise ConfigError(f"TRELLIS_SECRET_KEY needs at least {MIN_SECRET} characters")
        from cryptography.fernet import Fernet

        self._path = path
        self._box = Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))

    @contextmanager
    def _file(self) -> Iterator[dict[str, str]]:
        """The encrypted keys. Changes are saved at the end; the API and worker take turns."""
        import fcntl  # not on Windows, where there is a keychain

        self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(os.open(self._path, os.O_RDWR | os.O_CREAT, 0o600), "r+") as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            text = file.read()
            keys: dict[str, str] = json.loads(text) if text else {}
            before = dict(keys)
            yield keys
            if keys != before:
                file.seek(0)
                file.write(json.dumps(keys))
                file.truncate()

    def put(self, workspace_id: str, target_id: str, key: str) -> None:
        """See the port."""
        with self._file() as keys:
            keys[f"{workspace_id}/{target_id}"] = self._box.encrypt(key.encode()).decode()

    def get(self, workspace_id: str, target_id: str) -> str | None:
        """See the port."""
        from cryptography.fernet import InvalidToken

        with self._file() as keys:
            sealed = keys.get(f"{workspace_id}/{target_id}")
        try:
            return self._box.decrypt(sealed.encode()).decode() if sealed else None
        except InvalidToken:
            raise Unavailable(
                "a saved key can't be read: TRELLIS_SECRET_KEY has changed. Enter the key again"
            ) from None

    def delete(self, workspace_id: str, target_id: str) -> None:
        """See the port."""
        with self._file() as keys:
            keys.pop(f"{workspace_id}/{target_id}", None)


class MemorySecrets:
    """SecretStore for tests: nothing leaves the process."""

    def __init__(self) -> None:
        self._keys: dict[tuple[str, str], str] = {}

    def put(self, workspace_id: str, target_id: str, key: str) -> None:
        """See the port."""
        self._keys[(workspace_id, target_id)] = key

    def get(self, workspace_id: str, target_id: str) -> str | None:
        """See the port."""
        return self._keys.get((workspace_id, target_id))

    def delete(self, workspace_id: str, target_id: str) -> None:
        """See the port."""
        self._keys.pop((workspace_id, target_id), None)
