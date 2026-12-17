from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable, Mapping, Sequence


@dataclass(frozen=True)
class EmbeddingRequest:
    texts: Sequence[str]
    trace_id: str | None = None


@dataclass(frozen=True)
class EmbeddingConfig:
    api_base_url: str
    api_key: str
    model: str
    timeout_ms: int = 3000
    max_retries: int = 2
    retry_backoff_ms: int = 120

    @classmethod
    def from_env(cls, env: Mapping[str, str], *, prefix: str = "EMBEDDING") -> "EmbeddingConfig":
        def key(name: str, default: str | None = None) -> str:
            env_key = f"{prefix}_{name}"
            value = env.get(env_key, default)
            if value is None:
                raise ValueError(f"missing required environment variable: {env_key}")
            return value

        timeout_ms = int(key("TIMEOUT_MS", "3000"))
        max_retries = int(key("MAX_RETRIES", "2"))
        retry_backoff_ms = int(key("RETRY_BACKOFF_MS", "120"))
        return cls(
            api_base_url=key("API_BASE_URL"),
            api_key=key("API_KEY"),
            model=key("MODEL"),
            timeout_ms=timeout_ms,
            max_retries=max_retries,
            retry_backoff_ms=retry_backoff_ms,
        )


@dataclass(frozen=True)
class EmbeddingError(Exception):
    reason: str
    message: str
    retryable: bool = True

    def __str__(self) -> str:
        return self.message


class EmbeddingProvider(ABC):
    @abstractmethod
    def embed(self, request: EmbeddingRequest) -> list[list[float]]:
        raise NotImplementedError


HttpPostFn = Callable[[str, dict, dict, float], tuple[int, dict]]
