"""Write the API's schema for the web interface: frontend/lib/api/openapi.json.

Then `npm --prefix frontend run api` turns it into types. A test fails if the file is out of date.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from trellis_api.app import create_app

FILE = Path(__file__).parents[1] / "frontend" / "lib" / "api" / "openapi.json"


def schema() -> str:
    """The schema as the file holds it."""
    nothing: Any = None  # the schema needs no services
    return json.dumps(create_app(nothing).openapi(), indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(schema(), encoding="utf-8")
    print(f"wrote {FILE}")
