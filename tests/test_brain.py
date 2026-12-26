from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.brain import AgentBrain
from core.config import JarvisConfig
from core.memory import ConversationMemory
from core.tools import build_registry


class AgentBrainTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        memory_path = Path(self.temp_dir.name) / "memory.json"
        self.memory = ConversationMemory(str(memory_path))
        self.registry = build_registry(self.memory)
        self.config = JarvisConfig(memory_file=str(memory_path))
        self.brain = AgentBrain(self.config, self.memory, self.registry)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_llm_request_includes_latest_user_turn_once(self) -> None:
        self.memory.add_turn("user", "Earlier question")
        self.memory.add_turn("assistant", "Earlier answer")
        self.config.llm_enabled = True
        self.config.llm_base_url = "https://example.invalid/v1"

        with patch.object(
            self.brain,
            "_chat_completion",
            return_value={"content": "Hello.", "tool_calls": None},
        ) as chat_completion:
            response, should_exit = self.brain.think("Hello")

        self.assertEqual((response, should_exit), ("Hello.", False))
        messages = chat_completion.call_args.args[0]["messages"]
        self.assertEqual(
            [message["content"] for message in messages if message["role"] == "user"],
            ["Earlier question", "Hello"],
        )

    def test_llm_tool_schemas_use_chat_completions_shape(self) -> None:
        schema = self.registry.tool_schemas()[0]

        self.assertEqual(schema["type"], "function")
        self.assertIn("name", schema["function"])
        self.assertIn("parameters", schema["function"])

    def test_llm_tool_call_is_sent_with_its_result(self) -> None:
        tool_call = {
            "id": "call-1",
            "type": "function",
            "function": {"name": "get_time", "arguments": "{}"},
        }
        self.config.llm_enabled = True
        self.config.llm_base_url = "https://example.invalid/v1"

        with patch.object(
            self.brain,
            "_chat_completion",
            side_effect=[
                {"content": None, "tool_calls": [tool_call]},
                {"content": "The time is 3 PM.", "tool_calls": None},
            ],
        ) as chat_completion:
            response, should_exit = self.brain.think("What time is it?")

        self.assertEqual((response, should_exit), ("The time is 3 PM.", False))
        follow_up = chat_completion.call_args_list[1].args[0]["messages"]
        self.assertEqual(follow_up[-2]["role"], "assistant")
        self.assertEqual(follow_up[-2]["tool_calls"], [tool_call])
        self.assertEqual(follow_up[-1]["role"], "tool")

    def test_fallback_remembers_and_recalls_a_fact(self) -> None:
        saved, _ = self.brain.think("Remember that my favorite color is blue")
        recalled, _ = self.brain.think("What is my favorite color?")

        self.assertIn("remember", saved.lower())
        self.assertIn("blue", recalled.lower())

    def test_llm_failure_is_reported_without_running_fallback(self) -> None:
        self.config.llm_enabled = True
        self.config.llm_base_url = "https://example.invalid/v1"

        with self.assertLogs("core.brain", level="ERROR"):
            with patch.object(
                self.brain, "_think_llm", side_effect=RuntimeError("offline")
            ):
                response, should_exit = self.brain.think("What time is it?")

        self.assertIn("couldn't reach", response)
        self.assertFalse(should_exit)
        self.assertEqual(self.memory.get_history(), [])


if __name__ == "__main__":
    unittest.main()
