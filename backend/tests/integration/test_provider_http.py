"""The real provider client over real HTTP, against a local stub of the chat completions API."""

import json
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import LlmProvider, Settings
from app.main import create_app

from .client import CaseClient
from .conftest import Seed

requests: list[dict[str, Any]] = []


class ChatCompletionsStub(BaseHTTPRequestHandler):
    """Reads page 1 through the offered tool, then cites one value from what it was given."""

    # Keep connections open like a real provider, so a client pooled across runs is exposed.
    protocol_version = "HTTP/1.1"

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests.append({"authorization": self.headers["Authorization"], "body": body})
        tool_messages = [m for m in body["messages"] if m["role"] == "tool"]
        if tool_messages:
            page = json.loads(tool_messages[0]["content"])
            source = next(p for p in page["paragraphs"] if "36 running hours" in p["text"])
            cited = {"value": "36", "paragraph": source["ref"], "quote": "36 running hours"}
            name = next(
                t["function"]["name"]
                for t in body["tools"]
                if t["function"]["name"] not in ("get_evidence", "get_agreement")
            )
            call = (name, {"allowed_hours": cited})
        else:
            prompt = next(m["content"] for m in body["messages"] if m["role"] == "user")
            document_id = prompt.split()[1]
            call = ("get_evidence", {"document_id": document_id, "page": 1})
        self._reply(*call)

    def _reply(self, name: str, arguments: dict[str, Any]) -> None:
        function = {"name": name, "arguments": json.dumps(arguments)}
        message = {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": "call-1", "type": "function", "function": function}],
        }
        payload = json.dumps(
            {
                "id": "stub",
                "object": "chat.completion",
                "created": 0,
                "model": "stub-model",
                "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls"}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_: Any) -> None:
        return


@pytest.fixture
def stub_url() -> Iterator[str]:
    requests.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), ChatCompletionsStub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()
    server.server_close()


def test_the_configured_provider_works_repeatedly_and_concurrently(
    settings: Settings, seed: Seed, sample: CaseClient, stub_url: str
) -> None:
    configured = settings.model_copy(
        update={
            "llm_provider": LlmProvider.OPENAI,
            "llm_model": "stub-model",
            "llm_api_key": SecretStr("stub-key"),
            "llm_base_url": stub_url,
        }
    )
    with TestClient(create_app(configured)) as http:
        case = CaseClient(http, seed.case_id)
        assert http.get("/api/capabilities").json()["live_extraction"] is True
        document_id = case.documents("sale")[0]["id"]

        runs = [case.extract(document_id, "model")]
        with ThreadPoolExecutor(2) as pool:
            runs += pool.map(lambda _: case.extract(document_id, "model"), range(2))

    for run in runs:
        assert run.status_code == 201, run.text
        assert run.json()["input_tokens"] == 200
        assert run.json()["notes"] == []
    assert {request["authorization"] for request in requests} == {"Bearer stub-key"}
    assert len(requests) == 6
