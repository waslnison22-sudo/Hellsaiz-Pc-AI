"""Reasoning-model support tests (Gemma 4 E4B style) for the local provider."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


from hellsaiz_pc_ai.providers.openai_compatible import OpenAICompatibleProvider


class _FakeServer:
    """Minimal Chat Completions server with scripted responses."""

    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script = list(script)
        self.requests: list[dict[str, Any]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # noqa: ANN002 - silence
                return

            def do_GET(self):  # noqa: N802 - stdlib name
                body = json.dumps(
                    {"data": [{"id": "google/gemma-4-e4b"}, {"id": "qwen3-4b"}]}
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):  # noqa: N802 - stdlib name
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
                outer.requests.append(payload)
                index = min(len(outer.requests) - 1, len(outer.script) - 1)
                body = json.dumps(outer.script[index]).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/v1"


def _reasoning_response(reasoning: str, finish: str = "length") -> dict[str, Any]:
    return {
        "choices": [
            {
                "message": {"role": "assistant", "content": "", "reasoning_content": reasoning},
                "finish_reason": finish,
            }
        ]
    }


def _content_response(content: str) -> dict[str, Any]:
    return {
        "choices": [
            {"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}
        ]
    }


def test_reasoning_model_retries_with_thinking_disabled() -> None:
    with _FakeServer([_reasoning_response("model is thinking…"), _content_response("Привет!")]) as fake:
        provider = OpenAICompatibleProvider(fake.base_url, "google/gemma-4-e4b", timeout_seconds=15)
        message = provider.complete([{"role": "user", "content": "привет"}], [])["message"]

    assert message["content"] == "Привет!"
    assert len(fake.requests) == 2
    retry = fake.requests[1]
    assert retry["chat_template_kwargs"] == {"enable_thinking": False}
    assert retry["max_tokens"] >= fake.requests[0]["max_tokens"]
    # the first request must also carry a token budget for thinking models
    assert fake.requests[0]["max_tokens"] >= 512


def test_reasoning_falls_back_to_visible_reasoning_when_retry_is_empty() -> None:
    with _FakeServer([_reasoning_response("думаю о задаче"), _reasoning_response("всё ещё думаю")]) as fake:
        provider = OpenAICompatibleProvider(fake.base_url, "google/gemma-4-e4b", timeout_seconds=15)
        message = provider.complete([{"role": "user", "content": "привет"}], [])["message"]

    assert message["content"]  # never an empty answer
    assert message["content_from_reasoning"] is True
    assert "думаю" in message["content"]


def test_plain_model_answers_without_retry() -> None:
    with _FakeServer([_content_response("ok")]) as fake:
        provider = OpenAICompatibleProvider(fake.base_url, "qwen3-4b", timeout_seconds=15)
        message = provider.complete([{"role": "user", "content": "hi"}], [])["message"]

    assert message["content"] == "ok"
    assert len(fake.requests) == 1


def test_health_check_reports_available_models() -> None:
    with _FakeServer([_content_response("ok")]) as fake:
        provider = OpenAICompatibleProvider(fake.base_url, "google/gemma-4-e4b", timeout_seconds=15)
        health = provider.health_check()

    assert health["ok"] is True
    assert health["model_available"] is True
    assert "google/gemma-4-e4b" in health["models"]
