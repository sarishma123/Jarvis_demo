from __future__ import annotations

import threading
import unittest
from unittest.mock import patch

from core.config import JarvisConfig
from core.voice import VoiceEngine


class VoiceEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.voice = VoiceEngine(JarvisConfig(wake_word="hey darvis"))

    def test_wake_word_returns_command_spoken_in_same_utterance(self) -> None:
        with (
            patch.object(self.voice, "_record_utterance", return_value=b"audio"),
            patch.object(
                self.voice, "_transcribe", return_value="hey darvis what time is it"
            ),
        ):
            command = self.voice.listen_wake_word()

        self.assertEqual(command, "what time is it")

    def test_wake_word_listener_returns_when_stopped(self) -> None:
        stop_event = threading.Event()
        stop_event.set()

        with patch.object(self.voice, "_record_utterance") as record:
            command = self.voice.listen_wake_word(stop_event)

        self.assertEqual(command, "")
        record.assert_not_called()


if __name__ == "__main__":
    unittest.main()
