# src/enterprise_rag/rag/llm.py
"""The only place that talks to the language model. Swap models by changing settings."""

import json
import logging
from functools import lru_cache

import httpx

from enterprise_rag.core.config import settings

logger = logging.getLogger("enterprise_rag")


class LLMError(Exception):
    """The model is unreachable, missing, or returned something unusable."""


class OllamaClient:
    def __init__(self, base_url: str, model: str, keep_alive: str, timeout: float, client=None):
        self.model, self.keep_alive = model, keep_alive
        self._client = client or httpx.Client(base_url=base_url, timeout=timeout)

    def generate_json(self, system: str, user: str, schema: dict) -> dict:
        body = {
            "model": self.model,
            "stream": False,
            "format": schema,  # forces the reply to be valid JSON of this shape
            "keep_alive": self.keep_alive,  # keep the model loaded between questions
            "think": False,  # skip the model's written-out reasoning: much faster on a CPU
            # Keep the current model warm and cap output at a short answer-sized budget. This
            # avoids paying for long generations while leaving the configured model unchanged.
            "options": {"temperature": 0, "num_predict": 384},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            response = self._client.post("/api/chat", json=body)
            response.raise_for_status()
            result = json.loads(response.json()["message"]["content"])
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            logger.exception("LLM call failed model=%s", self.model)
            raise LLMError("The language model is unavailable.") from exc
        if not isinstance(result, dict):
            raise LLMError("The language model returned an unexpected reply.")
        return result


@lru_cache
def get_llm() -> OllamaClient:
    return OllamaClient(
        settings.ollama_base_url,
        settings.ollama_model,
        settings.ollama_keep_alive,
        settings.llm_timeout_seconds,
    )
