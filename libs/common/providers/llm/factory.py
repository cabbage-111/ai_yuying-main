from __future__ import annotations

import os
from typing import Mapping, Optional

from .openai_compatible import OpenAICompatibleLLMProvider


def build_llm_provider_from_env(
    env: Optional[Mapping[str, str]] = None,
) -> OpenAICompatibleLLMProvider:
    environ = dict(os.environ if env is None else env)
    provider = environ.get("LLM_PROVIDER", "openai_compatible").strip().lower()
    if provider != "openai_compatible":
        raise ValueError(f"Unsupported LLM_PROVIDER: {provider}")
    return OpenAICompatibleLLMProvider.from_env(environ)
