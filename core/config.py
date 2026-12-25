"""Jarvis configuration loaded from environment and .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env(key: str, default=None):
    return os.environ.get(key, default)


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class JarvisConfig:
    assistant_name: str = "DARVIS"
    user_name: str = "Sarishma"
    wake_word: str = "hey darvis"
    tts_voice: str = "en-US-AriaNeural"
    tts_rate: str = "+15%"
    stt_language: str = "en-US"
    energy_threshold: int = 3000
    pause_threshold: float = 0.8
    phrase_timeout: float = 8.0
    llm_enabled: bool = False
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    memory_file: str = "memory.json"
    log_file: str = "jarvis.log"
    debug: bool = False

    @classmethod
    def load(cls) -> "JarvisConfig":
        env_path = Path(".env")
        if env_path.exists():
            for raw in env_path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                os.environ.setdefault(key.strip(), val.strip())

        return cls(
            assistant_name=_env("ASSISTANT_NAME", "DARVIS"),
            user_name=_env("USER_NAME", "Sarishma"),
            wake_word=_env("WAKE_WORD", "hey darvis").lower(),
            tts_voice=_env("TTS_VOICE", "en-US-AriaNeural"),
            tts_rate=_env("TTS_RATE", "+15%"),
            stt_language=_env("STT_LANGUAGE", "en-US"),
            energy_threshold=int(_env("ENERGY_THRESHOLD", "3000") or 3000),
            pause_threshold=float(_env("PAUSE_THRESHOLD", "0.8") or 0.8),
            phrase_timeout=float(_env("PHRASE_TIMEOUT", "8.0") or 8.0),
            llm_enabled=_parse_bool(_env("LLM_ENABLED"), False),
            llm_base_url=_env("LLM_BASE_URL"),
            llm_api_key=_env("LLM_API_KEY"),
            llm_model=_env("LLM_MODEL", "gpt-4o-mini"),
            memory_file=_env("MEMORY_FILE", "memory.json"),
            log_file=_env("LOG_FILE", "jarvis.log"),
            debug=_parse_bool(_env("DEBUG"), False),
        )
