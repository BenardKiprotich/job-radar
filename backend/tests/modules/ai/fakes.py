from collections.abc import Iterator, Sequence
from typing import Any

from job_radar.modules.ai.provider import AiUnavailableError, ServerStatus

ADVERT_JSON: dict[str, Any] = {
    "requirements": [
        {"text": "At least 3 years of Java experience", "kind": "mandatory",
         "category": "skill", "skill": "Java", "years": 3},
        {"text": "Bachelor's degree in IT", "kind": "mandatory", "category": "education",
         "skill": None, "years": None},
        {"text": "Kubernetes is an added advantage", "kind": "desirable", "category": "skill",
         "skill": "Kubernetes", "years": None},
        {"text": "Expert in COBOL", "kind": "mandatory", "category": "skill",
         "skill": "COBOL", "years": 9},  # not in the advert text: must be dropped to null
    ],
    "degree": "Bachelor's degree in IT",
}  # fmt: skip


class FakeProvider:
    chat_model = "fake-chat"
    embed_model = "fake-embed"

    def __init__(self, *, down: bool = False) -> None:
        self.down = down
        self.json_calls = 0
        self.embed_calls = 0
        self.answer: dict[str, Any] = ADVERT_JSON

    def status(self) -> ServerStatus:
        if self.down:
            return ServerStatus(False, [], "Ollama is not reachable (ConnectError)")
        return ServerStatus(True, ["fake-chat:latest", "fake-embed"])

    def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if self.down:
            raise AiUnavailableError("Ollama is not reachable")
        self.json_calls += 1
        return self.answer

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if self.down:
            raise AiUnavailableError("Ollama is not reachable")
        self.embed_calls += 1
        # Texts that mention "java" point one way, everything else another.
        return [[1.0, 0.0] if "java" in t.lower() else [0.0, 1.0] for t in texts]

    def chat_stream(self, messages: Sequence[dict[str, str]]) -> Iterator[str]:
        if self.down:
            raise AiUnavailableError("Ollama is not reachable")
        self.last_messages = list(messages)
        yield from ("Hello ", "there")
