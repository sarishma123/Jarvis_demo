"""Agent brain: LLM-backed reasoning with tool use and a deterministic fallback."""

from __future__ import annotations

import json
import logging
import re
import urllib.request
from typing import Any

from .memory import ConversationMemory
from .tools import ToolRegistry

logger = logging.getLogger(__name__)


class AgentBrain:
    def __init__(self, config, memory: ConversationMemory, registry: ToolRegistry) -> None:
        self.config = config
        self.memory = memory
        self.registry = registry
        self._system_prompt = (
            f"You are {config.assistant_name}, a capable, warm, and discreet voice assistant "
            f"for {config.user_name}. Sound like a thoughtful person, not a command menu. "
            "Use conversation history to understand short follow-ups. Keep spoken replies concise "
            "and natural; do not use markdown, emojis, lists, or stage directions. Ask one clear "
            "question when important information is missing. Use tools for actions and factual "
            "lookups, and never claim an action succeeded unless its tool confirms it. "
            "When the user asks you to remember a fact, use the memory tool. "
            "When the user clearly says goodbye or asks to exit, call the exit tool."
        )

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def think(self, command: str) -> tuple[str, bool]:
        """Return (response_text, should_exit)."""
        if self.config.llm_enabled and self.config.llm_base_url:
            try:
                return self._think_llm(command)
            except Exception:
                logger.exception("Language model request failed")
                return (
                    "I couldn't reach the language service just now. Please check the "
                    "connection and try again.",
                    False,
                )
        return self._think_fallback(command)

    # ------------------------------------------------------------------ #
    # LLM path (OpenAI-compatible chat/completions via urllib)
    # ------------------------------------------------------------------ #
    def _think_llm(self, command: str) -> tuple[str, bool]:
        messages: list[dict[str, Any]] = [{"role": "system", "content": self._system_prompt}]
        messages.extend(self.memory.get_history())
        messages.append({"role": "user", "content": command})

        payload = {
            "model": self.config.llm_model,
            "messages": messages,
            "tools": self.registry.tool_schemas(),
            "tool_choice": "auto",
            "temperature": 0.4,
            "max_tokens": 400,
        }
        reply = self._chat_completion(payload)
        if reply is None:
            raise RuntimeError("empty LLM response")

        # Handle a single tool-call turn, then synthesize final answer.
        if reply.get("tool_calls"):
            messages.append({
                "role": "assistant",
                "content": None,
                "tool_calls": reply["tool_calls"],
            })
            for call in reply["tool_calls"]:
                name = call.get("function", {}).get("name", "")
                raw_args = call.get("function", {}).get("arguments", "{}")
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {}
                if not isinstance(args, dict):
                    args = {}
                result = self.registry.call(name, args)
                if result == "__EXIT__":
                    self.memory.add_turn("user", command)
                    self.memory.add_turn("assistant", "Goodbye.")
                    return "Goodbye.", True
                messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": result})
            final = self._chat_completion({
                "model": self.config.llm_model,
                "messages": messages,
                "temperature": 0.4,
                "max_tokens": 400,
            })
            text = (final or {}).get("content", "") or "I'm not sure how to respond to that."
        else:
            text = reply.get("content", "") or "I'm not sure how to respond to that."

        text = self._strip_markers(text)
        self.memory.add_turn("user", command)
        self.memory.add_turn("assistant", text)
        return text, False

    def _chat_completion(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        url = self.config.llm_base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Content-Type": "application/json",
        }
        if self.config.llm_api_key:
            headers["Authorization"] = f"Bearer {self.config.llm_api_key}"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8")
        obj = json.loads(body)
        choice = obj.get("choices", [{}])[0]
        msg = choice.get("message", {})
        result: dict[str, Any] = {"content": msg.get("content"), "tool_calls": msg.get("tool_calls")}
        return result

    # ------------------------------------------------------------------ #
    # Deterministic fallback (offline)
    # ------------------------------------------------------------------ #
    def _think_fallback(self, command: str) -> tuple[str, bool]:
        text = command.lower().strip()

        if any(word in text for word in ("exit", "quit", "goodbye", "bye")):
            self.memory.add_turn("user", command)
            self.memory.add_turn("assistant", "Goodbye.")
            return "Goodbye.", True

        recalled = re.search(
            r"\b(?:what|who)\s+(?:is|are)\s+(?:my\s+)?(.+)", text
        )
        if recalled and any(word in text for word in ("my ", "remember", "recall")):
            key = recalled.group(1).strip(" .?!")
            response = self.registry.call("get_fact", {"key": key})
        elif "time" in text:
            result = self.registry.call("get_time", {})
            response = f"The current time is {result}."
        elif "date" in text or "today" in text:
            result = self.registry.call("get_date", {})
            response = f"Today is {result}."
        elif "open" in text:
            target = re.sub(r"\b(open|launch|start)\b", "", text).strip()
            target = target.strip(" .?!")
            if any(site in target for site in ("google", "youtube")):
                url = "google.com" if "google" in target else "youtube.com"
                response = self.registry.call("open_url", {"url": url})
            else:
                response = self.registry.call("open_app", {"name": target or "app"})
        elif "search" in text or "look up" in text:
            query = re.sub(r"\b(search|look up|for)\b", "", text).strip(" .?!")
            response = self.registry.call("web_search", {"query": query or command})
        elif re.search(r"\b(remember|save)\b", text):
            match = re.search(
                r"\b(?:remember|save)(?:\s+that)?\s+(?:my\s+)?(.+?)\s+"
                r"(?:is|was|=)\s+(.+)",
                text,
            )
            if match:
                key, value = match.groups()
                response = self.registry.call(
                    "set_fact", {"key": key.strip(), "value": value.strip(" .?!")}
                )
            else:
                response = "What would you like me to remember?"
        elif any(w in text for w in ("calculate", "what is", "plus", "minus", "times")):
            m = re.search(r"([0-9\s\+\-\*\/\(\)\.]+)", command)
            response = self.registry.call("calculate", {"expression": m.group(1)}) if m else "Say the calculation you want me to do."
        elif any(w in text for w in ("system", "computer", "device")):
            response = self.registry.call("system_info", {})
        else:
            response = "I'm not sure about that. You can ask me for the time, date, to open an app, search the web, or remember a fact."

        self.memory.add_turn("user", command)
        self.memory.add_turn("assistant", response)
        return response, False

    @staticmethod
    def _strip_markers(text: str) -> str:
        text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
        text = re.sub(r"\*(.*?)\*", r"\1", text)
        text = re.sub(r"`(.*?)`", r"\1", text)
        text = re.sub(r"#+ ", "", text)
        text = re.sub(r"\n+", " ", text)
        return text.strip()
