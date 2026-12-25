"""Agent brain: LLM-backed reasoning with tool use and a deterministic fallback."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from .memory import ConversationMemory
from .tools import ToolRegistry


class AgentBrain:
    def __init__(self, config, memory: ConversationMemory, registry: ToolRegistry) -> None:
        self.config = config
        self.memory = memory
        self.registry = registry
        self._system_prompt = (
            f"You are {config.assistant_name}, a professional voice assistant for {config.user_name}. "
            "Speak naturally and concisely, optimized for text-to-speech. "
            "Prefer short sentences. Avoid markdown, emojis, bullet points, and special characters. "
            "Use the available tools when the user asks for time, date, opening apps/websites, "
            "searching, calculations, or remembering/recalling facts. "
            "If you cannot help with a tool, say so plainly. "
            "When the user says goodbye or wants to exit, call the exit tool."
        )

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def think(self, command: str) -> tuple[str, bool]:
        """Return (response_text, should_exit)."""
        if self.config.llm_enabled and self.config.llm_base_url:
            try:
                return self._think_llm(command)
            except Exception:  # noqa: BLE001
                # fall through to deterministic fallback on any LLM failure
                pass
        return self._think_fallback(command)

    # ------------------------------------------------------------------ #
    # LLM path (OpenAI-compatible chat/completions via urllib)
    # ------------------------------------------------------------------ #
    def _think_llm(self, command: str) -> tuple[str, bool]:
        self.memory.add_turn("user", command)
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
            for call in reply["tool_calls"]:
                name = call.get("function", {}).get("name", "")
                raw_args = call.get("function", {}).get("arguments", "{}")
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {}
                result = self.registry.call(name, args)
                if result == "__EXIT__":
                    self.memory.add_turn("assistant", "Goodbye.")
                    return "Goodbye.", True
                messages.append({"role": "assistant", "content": None, "tool_calls": [call]})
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

        if "time" in text:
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
        elif "remember" in text:
            response = "Tell me what you'd like me to remember, and I'll store it."
        elif "what" in text and ("remember" in text or "recall" in text):
            m = re.search(r"(?:remember|recall)\s+(?:that\s+)?(\w+)", text)
            key = m.group(1) if m else ""
            response = self.registry.call("get_fact", {"key": key}) if key else "Which fact would you like me to recall?"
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
