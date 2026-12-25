"""Short-term conversation history and long-term fact memory."""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Turn:
    role: str
    content: str
    timestamp: float = field(default_factory=time.time)


class ConversationMemory:
    def __init__(self, path: str = "memory.json", max_turns: int = 12):
        self.path = Path(path)
        self.max_turns = max_turns
        self._lock = threading.Lock()
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if self.path.exists():
            try:
                return json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass
        return {
            "user": {},
            "preferences": {},
            "facts": {},
            "turns": [],
        }

    def save(self) -> None:
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)

    def add_turn(self, role: str, content: str) -> None:
        with self._lock:
            self._data.setdefault("turns", []).append(
                asdict(Turn(role=role, content=content))
            )
            turns = self._data["turns"]
            if len(turns) > self.max_turns * 2:
                del turns[: len(turns) - self.max_turns * 2]
        self.save()

    def get_history(self) -> list[dict[str, str]]:
        with self._lock:
            turns = list(self._data.get("turns", []))
        return [{"role": t["role"], "content": t["content"]} for t in turns]

    def clear_history(self) -> None:
        with self._lock:
            self._data["turns"] = []
        self.save()

    def set_fact(self, key: str, value: Any) -> None:
        with self._lock:
            self._data.setdefault("facts", {})[key] = value
        self.save()

    def get_fact(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get("facts", {}).get(key, default)

    def get_user_info(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._data.get("user", {}))

    def set_user_info(self, key: str, value: Any) -> None:
        with self._lock:
            self._data.setdefault("user", {})[key] = value
        self.save()
