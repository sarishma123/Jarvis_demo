"""Tool registry for the Jarvis agent.

Tools are plain functions registered with a name, description and JSON schema.
The brain can request tool calls; the agent executes them here.
"""

from __future__ import annotations

import datetime as _dt
import math
import os
import platform
import re
import subprocess
import webbrowser
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    callable: Callable[..., str] = field(repr=False)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}
        self._register_defaults()

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def list_tools(self) -> list[Tool]:
        return list(self._tools.values())

    def tool_schemas(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                },
            }
            for t in self.list_tools()
        ]

    def call(self, name: str, arguments: dict[str, Any]) -> str:
        tool = self.get(name)
        if tool is None:
            return f"Unknown tool: {name}"
        try:
            return tool.callable(**arguments)
        except TypeError as exc:
            return f"Tool {name} received invalid arguments: {exc}"
        except Exception as exc:  # noqa: BLE001
            return f"Tool {name} failed: {exc}"

    # ------------------------------------------------------------------ #
    # Default tools
    # ------------------------------------------------------------------ #
    def _register_defaults(self) -> None:
        self.register(Tool(
            name="get_time",
            description="Get the current local time.",
            parameters={"type": "object", "properties": {}},
            callable=self._get_time,
        ))
        self.register(Tool(
            name="get_date",
            description="Get the current local date.",
            parameters={"type": "object", "properties": {}},
            callable=self._get_date,
        ))
        self.register(Tool(
            name="open_url",
            description="Open a website URL in the default browser.",
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string", "description": "URL to open"}},
                "required": ["url"],
            },
            callable=self._open_url,
        ))
        self.register(Tool(
            name="open_app",
            description="Open a local application by name.",
            parameters={
                "type": "object",
                "properties": {"name": {"type": "string", "description": "App name"}},
                "required": ["name"],
            },
            callable=self._open_app,
        ))
        self.register(Tool(
            name="web_search",
            description="Search the web for a query.",
            parameters={
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search query"}},
                "required": ["query"],
            },
            callable=self._web_search,
        ))
        self.register(Tool(
            name="set_fact",
            description="Remember a fact about the user.",
            parameters={
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "value": {"type": "string"},
                },
                "required": ["key", "value"],
            },
            callable=self._set_fact,
        ))
        self.register(Tool(
            name="get_fact",
            description="Recall a previously remembered fact.",
            parameters={
                "type": "object",
                "properties": {"key": {"type": "string"}},
                "required": ["key"],
            },
            callable=self._get_fact,
        ))
        self.register(Tool(
            name="calculate",
            description="Evaluate a simple arithmetic expression.",
            parameters={
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            },
            callable=self._calculate,
        ))
        self.register(Tool(
            name="system_info",
            description="Get basic system information.",
            parameters={"type": "object", "properties": {}},
            callable=self._system_info,
        ))
        self.register(Tool(
            name="exit",
            description="End the conversation.",
            parameters={"type": "object", "properties": {}},
            callable=self._exit,
        ))

    # ------------------------------------------------------------------ #
    # Implementations
    # ------------------------------------------------------------------ #
    def _get_time(self) -> str:
        return _dt.datetime.now().strftime("%I:%M %p")

    def _get_date(self) -> str:
        return _dt.datetime.now().strftime("%d %B %Y")

    def _open_url(self, url: str) -> str:
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        if webbrowser.open(url):
            return f"Opening {url}."
        return f"I couldn't open {url}."

    def _open_app(self, name: str) -> str:
        mapping = {
            "chrome": ["chrome"],
            "calculator": ["calc"],
            "notepad": ["notepad"],
            "vscode": ["code"],
            "visual studio code": ["code"],
        }
        normalized = name.strip().lower()
        command = mapping.get(normalized)
        if command is None:
            return "I can open Chrome, Calculator, Notepad, or Visual Studio Code."
        try:
            subprocess.Popen(command)
        except OSError:
            return f"I couldn't open {name}. Check that it is installed."
        return f"Opening {name}."

    def _web_search(self, query: str) -> str:
        webbrowser.open("https://www.google.com/search?q=" + query.replace(" ", "+"))
        return f"Searching the web for {query}."

    def _set_fact(self, key: str, value: str, memory) -> str:
        memory.set_fact(key, value)
        return f"I'll remember that {key} is {value}."

    def _get_fact(self, key: str, memory) -> str:
        value = memory.get_fact(key)
        if value is None:
            return f"I don't have a fact for {key}."
        return f"{key} is {value}."

    def _calculate(self, expression: str) -> str:
        safe = re.sub(r"[^0-9\s\+\-\*\/\(\)\.]", "", expression)
        if not safe:
            return "I couldn't parse that expression."
        try:
            result = eval(safe, {"__builtins__": {}}, {"math": math})
            return str(result)
        except Exception:
            return "I couldn't calculate that."

    def _system_info(self) -> str:
        return f"{platform.system()} {platform.release()} on {platform.machine()}"

    def _exit(self) -> str:
        return "__EXIT__"


def build_registry(memory) -> ToolRegistry:
    registry = ToolRegistry()
    # Bind memory-aware tools.
    for name in ("set_fact", "get_fact"):
        tool = registry.get(name)
        if tool is not None:
            fn = tool.callable
            bound = (lambda f, m=memory: lambda **kw: f(memory=m, **kw))(fn)
            tool.callable = bound
    return registry
