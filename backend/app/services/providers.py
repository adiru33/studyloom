import hashlib
import math
import re
import time
from collections.abc import Sequence
from typing import Any, Protocol

import httpx
from langchain_core.messages import BaseMessage

from app.config import EMBEDDING_DIM, settings


class ProviderUnavailable(RuntimeError):
    pass


class Embeddings(Protocol):
    def embed(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]: ...


class ChatModel(Protocol):
    def generate(self, messages: Sequence[BaseMessage], schema: dict) -> str: ...


def request_json(url: str, payload: dict, headers: dict | None = None) -> Any:
    cfg = settings()
    with httpx.Client(
        timeout=httpx.Timeout(cfg.ai_timeout_seconds, connect=5.0), trust_env=False
    ) as client:
        for attempt in range(2):
            try:
                response = client.post(url, json=payload, headers=headers)
            except (httpx.NetworkError, httpx.TimeoutException):
                if attempt == 0:
                    time.sleep(0.4)
                    continue
                break
            if response.is_success:
                try:
                    return response.json()
                except ValueError:
                    break
            if attempt == 0 and response.status_code in {429, 502, 503, 504}:
                retry = response.headers.get("Retry-After", "0.5")
                try:
                    delay = float(retry)
                except ValueError:
                    delay = 0.5
                if math.isfinite(delay) and delay <= 4:
                    time.sleep(max(delay, 0.25))
                    continue
            break
    raise ProviderUnavailable("The AI provider is temporarily unavailable. Please try again.")


class OllamaEmbeddings:
    def embed(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]:
        cfg = settings()
        prefix = "search_query: " if query else "search_document: "
        inputs = [
            prefix + text if cfg.embedding_model.startswith("nomic-embed-text") else text
            for text in texts
        ]
        result = request_json(
            f"{cfg.ollama_url.rstrip('/')}/api/embed",
            {
                "model": cfg.embedding_model,
                "input": inputs,
                "truncate": False,
            },
        )
        vectors = result.get("embeddings", []) if isinstance(result, dict) else []
        if len(vectors) != len(inputs) or any(not valid_vector(vector) for vector in vectors):
            raise ProviderUnavailable(
                f"The embedding model must return {EMBEDDING_DIM} finite values."
            )
        return vectors


def valid_vector(vector: Any) -> bool:
    return (
        isinstance(vector, list)
        and len(vector) == EMBEDDING_DIM
        and all(isinstance(value, (int, float)) and math.isfinite(value) for value in vector)
        and any(value != 0 for value in vector)
    )


class MockEmbeddings:
    def embed(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * EMBEDDING_DIM
            for term in set(re.findall(r"\w+", text.casefold())):
                number = int.from_bytes(hashlib.blake2s(term.encode(), digest_size=4).digest())
                vector[number % EMBEDDING_DIM] = 1.0
            vectors.append(vector)
        return vectors


class HttpChat:
    def generate(self, messages: Sequence[BaseMessage], schema: dict) -> str:
        cfg = settings()
        body = [
            {"role": "system" if m.type == "system" else "user", "content": m.content}
            for m in messages
        ]
        try:
            if cfg.llm_provider == "ollama":
                result = request_json(
                    f"{cfg.ollama_url.rstrip('/')}/api/chat",
                    {
                        "model": cfg.llm_model or "qwen2.5:7b",
                        "messages": body,
                        "format": schema,
                        "stream": False,
                        "options": {"temperature": 0.1, "num_ctx": 8192, "num_predict": 2000},
                    },
                )
                content = result["message"]["content"]
            else:
                groq = cfg.llm_provider == "groq"
                url = "https://api.groq.com/openai/v1" if groq else cfg.openai_base_url.rstrip("/")
                api_key = cfg.groq_api_key if groq else cfg.openai_api_key
                model = cfg.llm_model or ("openai/gpt-oss-20b" if groq else "gpt-4.1-mini")
                result = request_json(
                    f"{url}/chat/completions",
                    {
                        "model": model,
                        "messages": body,
                        "temperature": 0.1,
                        "max_completion_tokens": 2000,
                        "response_format": {"type": "json_object"},
                    },
                    {"Authorization": f"Bearer {api_key.get_secret_value()}"},
                )
                content = result["choices"][0]["message"]["content"]
            if isinstance(content, str) and content.strip():
                return content
        except (KeyError, TypeError, IndexError):
            pass
        raise ProviderUnavailable("The AI provider did not return a readable reply. Please retry.")


def embeddings() -> Embeddings:
    return MockEmbeddings() if settings().embedding_provider == "mock" else OllamaEmbeddings()
