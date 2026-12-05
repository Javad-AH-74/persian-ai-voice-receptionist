"""Small dependency-free Ollama client with strict structured outputs."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .prompts import SYSTEM_PROMPT, user_prompt
from .schemas import AgentAnalysis


class OllamaError(RuntimeError):
    """A local Ollama request failed or returned an invalid response."""


@dataclass(frozen=True)
class OllamaConfig:
    model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
    host: str = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
    timeout_seconds: float = 90.0

    def api_url(self, path: str) -> str:
        host = self.host.rstrip("/")
        if not host.startswith(("http://", "https://")):
            host = f"http://{host}"
        return f"{host}{path}"


class OllamaClient:
    def __init__(self, config: OllamaConfig | None = None) -> None:
        self.config = config or OllamaConfig()

    def analyze(
        self,
        text: str,
        *,
        known_name: str | None = None,
        known_phone: str | None = None,
    ) -> AgentAnalysis:
        if not text.strip():
            raise ValueError("Patient text cannot be empty.")
        payload = {
            "model": self.config.model,
            "stream": False,
            "format": AgentAnalysis.json_schema(),
            "options": {"temperature": 0},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt(text, known_name, known_phone)},
            ],
        }
        response = self._request("/api/chat", payload)
        try:
            content = response["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise OllamaError("Ollama response did not contain message.content.") from exc
        if not isinstance(content, str):
            raise OllamaError("Ollama message.content was not text.")
        try:
            return AgentAnalysis.from_json(content)
        except ValueError as exc:
            raise OllamaError(f"Ollama returned invalid structured output: {exc}") from exc

    def list_models(self) -> list[str]:
        response = self._request("/api/tags", None)
        models = response.get("models", [])
        if not isinstance(models, list):
            raise OllamaError("Ollama returned an invalid model list.")
        return [item["name"] for item in models if isinstance(item, dict) and "name" in item]

    def _request(self, path: str, payload: dict[str, Any] | None) -> dict[str, Any]:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(
            self.config.api_url(path),
            data=data,
            headers={"Content-Type": "application/json"},
            method="GET" if payload is None else "POST",
        )
        try:
            with urlopen(request, timeout=self.config.timeout_seconds) as response:
                raw = response.read().decode("utf-8")
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise OllamaError(f"Ollama HTTP {exc.code}: {detail[:300]}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise OllamaError(
                f"Cannot reach Ollama at {self.config.host}. Start it with `ollama serve`."
            ) from exc
        try:
            decoded = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise OllamaError("Ollama returned malformed JSON.") from exc
        if not isinstance(decoded, dict):
            raise OllamaError("Ollama response must be a JSON object.")
        if decoded.get("error"):
            raise OllamaError(f"Ollama error: {decoded['error']}")
        return decoded
