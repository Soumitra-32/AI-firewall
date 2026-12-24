"""Runs against a small stand-in server, so Ollama does not need to be installed."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, ClassVar

import pytest

from app.agent.llm import ModelUnavailableError, build_live_model
from app.agent.session import AgentSession, CallStatus, new_firewall
from app.config import Provider, Settings


class FakeOllama(BaseHTTPRequestHandler):
    show: ClassVar[tuple[int, Any]]
    chat_requests: ClassVar[list[dict[str, Any]]]

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            self._send(*self.show)
        elif self.path == "/v1/chat/completions":
            self.chat_requests.append(body)
            self._send(200, self._completion(body))
        else:
            self._send(404, {})

    def _completion(self, body: dict[str, Any]) -> dict[str, Any]:
        """Call a tool first, then answer once its result comes back."""
        message: dict[str, Any] = {"role": "assistant", "content": "It is 32."}
        if body["messages"][-1]["role"] != "tool":
            function = {"name": "calculator", "arguments": '{"expression": "128 / 4"}'}
            call = {"id": "1", "type": "function", "function": function}
            message = {"role": "assistant", "content": "", "tool_calls": [call]}
        choice = {"index": 0, "message": message, "finish_reason": "stop"}
        return {
            "id": "x",
            "object": "chat.completion",
            "created": 0,
            "model": "m",
            "choices": [choice],
        }

    def _send(self, status: int, body: Any) -> None:
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def ollama() -> Iterator[Settings]:
    FakeOllama.show = (200, {"capabilities": ["completion", "tools"]})
    FakeOllama.chat_requests = []
    server = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Settings(ollama_url=f"http://127.0.0.1:{server.server_port}/")
    server.shutdown()
    server.server_close()


def test_a_local_model_can_use_tools(ollama: Settings) -> None:
    model = build_live_model(ollama, Provider.OLLAMA, "llama3.2:1b")
    turn = AgentSession(model, firewall=new_firewall()).send("What is 128 divided by 4?")
    assert [(step.tool, step.status) for step in turn.steps] == [
        ("calculator", CallStatus.EXECUTED)
    ]
    assert turn.reply == "It is 32."
    assert FakeOllama.chat_requests[0]["model"] == "llama3.2:1b"
    assert len(FakeOllama.chat_requests[0]["tools"]) == 6


@pytest.mark.parametrize(
    ("show", "message"),
    [
        ((404, {"error": "model not found"}), "ollama pull tiny"),
        ((200, {"capabilities": ["completion"]}), "cannot call tools"),
        ((500, {}), "error \\(500\\)"),
        ((200, ["unexpected"]), "OLLAMA_URL"),
    ],
)
def test_problems_are_explained_before_a_run_starts(
    ollama: Settings, show: tuple[int, Any], message: str
) -> None:
    FakeOllama.show = show
    with pytest.raises(ModelUnavailableError, match=message):
        build_live_model(ollama, Provider.OLLAMA, "tiny")


def test_older_versions_without_capabilities_are_accepted(ollama: Settings) -> None:
    FakeOllama.show = (200, {"license": "MIT"})
    assert build_live_model(ollama, Provider.OLLAMA, "tiny")


def test_ollama_not_running() -> None:
    settings = Settings(ollama_url="http://127.0.0.1:1")
    with pytest.raises(ModelUnavailableError, match="Start Ollama"):
        build_live_model(settings, Provider.OLLAMA, "tiny")
