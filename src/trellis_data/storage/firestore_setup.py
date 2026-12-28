"""Opens Firestore safely: checks the credentials file, the database and its access rules."""

from __future__ import annotations

import re
import stat
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from trellis_data.config.yaml_taxonomy import FirestoreConfig
from trellis_data.domain.errors import StorageError

TIMEOUT_S = 20
SCOPE = "https://www.googleapis.com/auth/cloud-platform"
SIGN_IN_TIMEOUT_S = 10
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)
_ALLOW = re.compile(r"\ballow\b[^;]*;")


def check_credentials_file(path: Path | None, repo: Path) -> Path:
    """The real path of the key file; refuses a missing, shared or in-repo file."""
    if path is None:
        raise StorageError("set TRELLIS_FIRESTORE_CREDENTIALS to the service-account file")
    real = path.expanduser().resolve()
    for candidate in (path.expanduser().absolute(), real):
        if candidate.is_relative_to(repo.absolute()) or candidate.is_relative_to(repo.resolve()):
            raise StorageError(
                "the Firestore credentials file is inside the repo; move it to ~/.trellis/secrets"
            )
    if not real.is_file():
        raise StorageError("the Firestore credentials file does not exist")
    if stat.S_IMODE(real.stat().st_mode) & 0o077:
        raise StorageError("other users can read the Firestore credentials file; chmod 600 it")
    return real


def rules_deny_all(source: str) -> bool:
    """True if every `allow` in a rules file is `if false`."""
    allows = _ALLOW.findall(_COMMENT.sub("", source))
    return all(re.search(r":\s*if\s+false\s*;$", a) for a in allows)


@dataclass(frozen=True)
class DatabaseFacts:
    """What Google reports about the database (None = this account may not ask)."""

    location: str | None
    edition: str | None
    free_tier: bool | None
    denies_public_access: bool | None

    def problems(self, config: FirestoreConfig) -> list[str]:
        """Reasons not to write to this database."""
        found = []
        if self.location not in (None, config.location):
            found.append(f"the database is in {self.location}, not {config.location}")
        if self.edition not in (None, config.edition):
            found.append(f"the database edition is {self.edition}, not {config.edition}")
        if self.free_tier is False:
            found.append("the database has no free tier")
        if self.denies_public_access is False:
            found.append(
                "the access rules let people without your key in; "
                "publish firebase/firestore.rules first"
            )
        elif self.denies_public_access is None:
            found.append("the access rules could not be confirmed as deny-all")
        return found

    def unknown(self) -> list[str]:
        """Checks this account wasn't allowed to make."""
        names = {
            "location": self.location,
            "edition": self.edition,
            "free tier": self.free_tier,
        }
        return [name for name, value in names.items() if value is None]


def _facts(session: Any, project: str) -> DatabaseFacts:
    def fetch(url: str) -> dict[str, Any] | None:
        reply = session.get(url, timeout=TIMEOUT_S)
        if reply.status_code == 403:
            return None
        if reply.status_code != 200:
            raise StorageError(f"Google replied {reply.status_code} when checking the database")
        data: dict[str, Any] = reply.json()
        return data

    database = fetch(f"https://firestore.googleapis.com/v1/projects/{project}/databases/(default)")
    rules_api = "https://firebaserules.googleapis.com/v1/"
    release = fetch(f"{rules_api}projects/{project}/releases")
    denies: bool | None = None
    if release is not None:
        names = [
            r["rulesetName"]
            for r in release.get("releases", [])
            if r["name"].split("/")[-1] == "cloud.firestore"
        ]
        rulesets = [fetch(rules_api + name) for name in names]
        texts = [f["content"] for r in rulesets if r for f in r["source"]["files"]]
        if texts and None not in rulesets:
            denies = all(rules_deny_all(t) for t in texts)
    if database is None:
        return DatabaseFacts(None, None, None, denies)
    return DatabaseFacts(
        database.get("locationId"),
        database.get("databaseEdition"),
        bool(database.get("freeTier")),
        denies,
    )


def open_firestore(path: Path | None, repo: Path) -> tuple[Any, Callable[[], DatabaseFacts]]:
    """A client, and a function that asks Google for the facts to check before writing.

    Never logs the key or project.
    """
    key = check_credentials_file(path, repo)
    try:
        from google.auth.exceptions import GoogleAuthError
        from google.auth.transport.requests import AuthorizedSession, Request
        from google.cloud import firestore
        from google.oauth2 import service_account
        from requests import RequestException
    except ImportError as exc:
        raise StorageError("Firestore support isn't installed: uv sync --extra firestore") from exc
    try:
        account: Any = service_account.Credentials  # google-auth ships partial types
        open_session: Any = AuthorizedSession
        credentials = account.from_service_account_file(str(key))
        credentials = credentials.with_scopes([SCOPE])
        # Sign in now: with no network this fails in seconds, the client alone takes minutes.
        credentials.refresh(partial(Request(), timeout=SIGN_IN_TIMEOUT_S))
        session = open_session(credentials)
    except (GoogleAuthError, RequestException, ValueError) as exc:
        raise StorageError(f"can't open Firestore ({type(exc).__name__})") from exc

    def facts() -> DatabaseFacts:
        try:
            return _facts(session, credentials.project_id)
        except (GoogleAuthError, RequestException, ValueError) as exc:
            raise StorageError(f"can't reach Firestore ({type(exc).__name__})") from exc

    return firestore.Client(project=credentials.project_id, credentials=credentials), facts
