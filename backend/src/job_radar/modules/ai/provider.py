"""The only code that talks to a model server. Everything else uses `AiProvider`, so tests use a
fake and the models can be swapped by changing a setting.

Ollama runs on this machine; nothing is sent to the internet.
"""

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

CONTEXT_TOKENS = 8192


class AiUnavailableError(Exception):
    """The model server cannot be reached, or the model is not installed / answered badly."""


@dataclass(frozen=True)
class ServerStatus:
    reachable: bool
    installed: list[str]
    error: str | None = None


class AiProvider(Protocol):
    chat_model: str
    embed_model: str

    def status(self) -> ServerStatus: ...

    def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        """One answer that must follow `schema` (temperature 0). Raises AiUnavailableError."""
        ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...

    def chat_stream(self, messages: Sequence[dict[str, str]]) -> Iterator[str]: ...


class OllamaProvider:
    def __init__(self, base_url: str, chat_model: str, embed_model: str, timeout: float) -> None:
        self.chat_model = chat_model
        self.embed_model = embed_model
        self._client = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout)

    def status(self) -> ServerStatus:
        try:
            response = self._client.get("/api/tags", timeout=3.0)
            response.raise_for_status()
            names = [str(m.get("name", "")) for m in response.json().get("models", [])]
        except (httpx.HTTPError, ValueError) as error:
            return ServerStatus(False, [], f"Ollama is not reachable ({type(error).__name__})")
        return ServerStatus(True, names)

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._client.post(path, json=body)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as error:
            detail = error.response.text[:200]
            raise AiUnavailableError(
                f"Ollama answered {error.response.status_code}: {detail}"
            ) from error
        except (httpx.HTTPError, ValueError) as error:
            raise AiUnavailableError(f"Ollama request failed ({type(error).__name__})") from error
        if not isinstance(data, dict):
            raise AiUnavailableError("Ollama returned an unexpected answer")
        return data

    def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        data = self._post(
            "/api/chat",
            {
                "model": self.chat_model,
                "stream": False,
                "format": schema,
                "options": {"temperature": 0, "num_ctx": CONTEXT_TOKENS},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            },
        )
        content = (data.get("message") or {}).get("content", "")
        try:
            parsed = json.loads(content)
        except ValueError as error:
            raise AiUnavailableError("The model did not return valid JSON") from error
        if not isinstance(parsed, dict):
            raise AiUnavailableError("The model did not return a JSON object")
        return parsed

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        data = self._post("/api/embed", {"model": self.embed_model, "input": list(texts)})
        vectors = data.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise AiUnavailableError("Ollama returned the wrong number of embeddings")
        return [[float(x) for x in v] for v in vectors]

    def chat_stream(self, messages: Sequence[dict[str, str]]) -> Iterator[str]:
        body = {
            "model": self.chat_model,
            "stream": True,
            "options": {"temperature": 0.3, "num_ctx": CONTEXT_TOKENS},
            "messages": list(messages),
        }
        try:
            with self._client.stream("POST", "/api/chat", json=body) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    piece = json.loads(line)
                    text = (piece.get("message") or {}).get("content", "")
                    if text:
                        yield text
                    if piece.get("done"):
                        return
        except (httpx.HTTPError, ValueError) as error:
            raise AiUnavailableError(f"Ollama chat failed ({type(error).__name__})") from error
