"""A whole Trellis App in a temp folder: fake keychain, fake clock, fake network."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from trellis_api.app import PREFIX, create_app
from trellis_app.adapters.secrets import MemorySecrets
from trellis_app.container import AppContainer
from trellis_app.domain.errors import Invalid
from trellis_app.domain.models import CatalogueRow, Context, TrellisChoice
from trellis_core.domain.cases import GraderSpec, TestCase
from trellis_core.domain.enums import Category
from trellis_worker.main import build_worker

MODELS = """
providers:
  groq: {base_url: "https://groq.test/v1", api_key_env: GROQ_API_KEY, free_check: listed,
         daily_cap_per_model: 5, min_interval_s: 0,
         no_training_terms: {url: "https://groq.test/terms", checked: 2026-12-29,
                             says: "never trains on inputs or outputs"}}
  gemini: {base_url: "https://gemini.test/v1", api_key_env: GEMINI_API_KEY, free_check: listed,
           daily_cap_per_model: 4, min_interval_s: 0}
models:
  - {name: free-model, maker: A, provider: groq, model: a/free, roles: [ranked]}
  - {name: free-judge, maker: B, provider: gemini, model: b/judge, roles: [judge],
     params: {json_mode: true}}
  - {name: client-judge, maker: C, provider: groq, model: c/judge, roles: [client_judge],
     daily_cap: 4}
"""
ENV = {"GROQ_API_KEY": "groq-secret-key-1", "GEMINI_API_KEY": "gemini-secret-key-1"}


@dataclass
class FakeClock:
    time: datetime = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)

    def now(self) -> datetime:
        self.time += timedelta(milliseconds=1)
        return self.time

    def monotonic(self) -> float:
        return self.time.timestamp()

    def forward(self, **by: float) -> None:
        self.time += timedelta(**by)


class FakeLibrary:
    def catalogue(self) -> list[CatalogueRow]:
        rows = [("payments", "cards", 2), ("payments", "upi_lite", 0)]
        return [
            CatalogueRow(sector="bfsi", subsector=s, task=t, status="active", cases=n)
            for s, t, n in rows
        ]

    def choose(self, choices: list[TrellisChoice]) -> list[TestCase]:
        if any(c.sector != "bfsi" for c in choices):
            raise Invalid("the Trellis catalogue has no such sector")
        return [trellis_case(1), trellis_case(2)]


def trellis_case(n: int) -> TestCase:
    return TestCase(
        id=f"bfsi-crd-00{n}",
        category=Category.GROUNDEDNESS,
        input=f"Card question {n}?",
        graders=[GraderSpec(type="contains_all", params={"values": ["30 days"]})],
        metadata={"subsector": "payments", "task": "cards", "expected_answer": "30 days",
                  "source": {"quote": "Notice of 30 days."}},
    )  # fmt: skip


def grade_points(*missed: str, unsure: str = "", reason: str = "matches") -> Any:
    """A judge that answers every point it is asked, or a whole rubric. Missed: words in a point."""

    def reply(body: dict[str, Any]) -> str:
        asked = json.loads(body["messages"][1]["content"])
        if "rubric" in asked:
            return json.dumps({"passed": not missed, "score": 1, "reason": reason})
        points = []
        for p in asked["points"]:
            result = "fail" if any(m in p["point"] for m in missed) else "pass"
            if unsure and unsure in p["point"]:
                result = "unsure"
            points.append({"n": p["n"], "result": result, "reason": reason})
        return json.dumps({"points": points})

    return reply


@dataclass
class Network:
    """Plays the client's system and the free model providers. Records what was sent."""

    answer: Callable[[dict[str, Any]], Any] = lambda body: {"reply": f"You said {body['q']}"}
    model_reply: Callable[[dict[str, Any]], httpx.Response | str] = lambda body: "30 days"
    judge_reply: Callable[[dict[str, Any]], httpx.Response | str] = field(
        default_factory=grade_points
    )
    client: list[httpx.Request] = field(default_factory=list)
    models: list[dict[str, Any]] = field(default_factory=list)

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host == "client.test":
            self.client.append(request)
            body = json.loads(request.content) if request.content else dict(request.url.params)
            reply = self.answer(body)
            if isinstance(reply, Exception):
                raise reply
            return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)
        if request.method == "GET":
            return httpx.Response(
                200, json={"data": [{"id": "a/free"}, {"id": "b/judge"}, {"id": "c/judge"}]}
            )
        body = json.loads(request.content)
        self.models.append(body)
        said = self.model_reply(body) if body["model"] == "a/free" else self.judge_reply(body)
        if isinstance(said, httpx.Response):
            return said
        return httpx.Response(200, json={"choices": [{"message": {"content": said}}]})


TARGET: dict[str, Any] = {
    "name": "Support bot",
    "url": "https://client.test/chat",
    "request_format": "custom",
    "request_template": {"q": "{question}", "past": "{history}"},
    "answer_path": "$.reply",
}
CASE: dict[str, Any] = {"id": "c1", "question": "hello", "must_include": ["hello"]}


class Trellis:
    """The app as its tests use it: the API through a client, and a worker."""

    def __init__(self, folder: Path) -> None:
        (folder / "repo" / "config").mkdir(parents=True)
        (folder / "repo" / "config" / "models.yaml").write_text(MODELS)
        self.home = folder / "home"
        self.clock = FakeClock()
        self.network = Network()
        self.secrets = MemorySecrets()
        self.app = AppContainer(
            folder / "repo", self.home, FakeLibrary, self.secrets, clock=self.clock,
            transport=httpx.MockTransport(self.network), env=ENV,
        )  # fmt: skip
        self.http = TestClient(create_app(self.app), base_url="http://localhost")
        self.worker = build_worker(self.app, ENV, httpx.MockTransport(self.network))

    def call(self, method: str, path: str, status: int = 200, **kwargs: Any) -> Any:
        response = self.http.request(method, PREFIX + path, **kwargs)
        assert response.status_code == status, f"{path}: {response.status_code} {response.text}"
        if response.status_code == 204:
            return None
        is_json = response.headers["content-type"].startswith("application/json")
        return response.json() if is_json else response.text

    def get(self, path: str, status: int = 200, **kwargs: Any) -> Any:
        return self.call("GET", path, status, **kwargs)

    def post(self, path: str, json: Any = None, status: int = 200, **kwargs: Any) -> Any:
        return self.call("POST", path, status, json=json, **kwargs)

    def put(self, path: str, json: Any, status: int = 200) -> Any:
        return self.call("PUT", path, status, json=json)

    def delete(self, path: str, status: int = 204) -> Any:
        return self.call("DELETE", path, status)

    @property
    def ctx(self) -> Context:
        return self.app.accounts.default()

    def allow_groq(self) -> None:
        self.put("/settings", {"allow_outside_processing": True, "outside_providers": ["groq"]})

    def add_target(self, key: str | None = None, **changes: Any) -> dict[str, Any]:
        body = {"target": {**TARGET, **changes}, "key": key}
        return self.post("/targets", body, 201)

    def add_pack(self, *cases: dict[str, Any], name: str = "Mine", accept: bool = True) -> str:
        pack = self.post("/packs", {"name": name}, 201)["id"]
        self.upload(pack, *cases)
        if accept:
            self.post(f"/packs/{pack}/review", {"status": "accepted"})
        return pack

    def upload(self, pack: str, *cases: dict[str, Any]) -> Any:
        text = "\n".join(json.dumps(c, ensure_ascii=False) for c in cases)
        return self.post(f"/packs/{pack}/upload?format=jsonl", content=text.encode())

    def start(self, status: int = 201, **spec: Any) -> Any:
        return self.post("/runs", spec, status)

    async def work(self) -> None:
        while await self.worker.run_once():
            pass

    async def finished(self, **spec: Any) -> str:
        run = self.start(**spec)["run"]["id"]
        await self.work()
        state = self.get(f"/runs/{run}")["progress"]
        assert state["state"] == "done", state
        return run


@pytest.fixture
def trellis(tmp_path: Path) -> Trellis:
    return Trellis(tmp_path)
