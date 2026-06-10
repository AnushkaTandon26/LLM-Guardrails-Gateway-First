from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    gateway_name: str = os.getenv("GATEWAY_NAME", "llm-guardrails-gateway")
    environment: str = os.getenv("ENVIRONMENT", "local")
    default_provider: str = os.getenv("DEFAULT_PROVIDER", "mock")
    max_prompt_chars: int = int(os.getenv("MAX_PROMPT_CHARS", "4000"))
    max_output_chars: int = int(os.getenv("MAX_OUTPUT_CHARS", "2000"))
    request_history_limit: int = int(os.getenv("REQUEST_HISTORY_LIMIT", "60"))
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))
    app_version: str = os.getenv("APP_VERSION", "2.0.0")


settings = Settings()
