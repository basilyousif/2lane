"""Stream local chat responses from Ollama's NDJSON API."""

import json
from collections.abc import AsyncGenerator

import httpx

from gateway.backends import BackendError, Profile, Usage


class OllamaBackend:
    def __init__(
        self,
        base_url: str,
        fast_model: str,
        strong_model: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.base_url = base_url
        self.models: dict[Profile, str] = {"fast": fast_model, "strong": strong_model}
        self.transport = transport

    def model_for(self, profile: Profile) -> str:
        return self.models[profile]

    async def stream(self, prompt: str, profile: Profile) -> AsyncGenerator[str | Usage, None]:
        payload = {
            "model": self.model_for(profile),
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "options": {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 96},
        }
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url, timeout=30, transport=self.transport, trust_env=False
            ) as client:
                async with client.stream("POST", "/api/chat", json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        frame = json.loads(line)
                        if frame.get("error"):
                            raise BackendError("The model server reported an error.")
                        text = frame.get("message", {}).get("content", "")
                        if not isinstance(text, str):
                            raise ValueError("Expected a text chunk.")
                        if text:
                            yield text
                        if frame.get("done") is True:
                            yield Usage(frame.get("prompt_eval_count"), frame.get("eval_count"))
                            return
        except (httpx.HTTPError, ValueError, TypeError, AttributeError) as error:
            raise BackendError("The model server did not return a valid stream.") from error
        raise BackendError("The model server ended the stream early.")
