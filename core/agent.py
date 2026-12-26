"""Jarvis agent: wake-word -> listen -> think -> speak loop."""

from __future__ import annotations

import logging
import signal
import sys
import threading
from typing import Callable, Optional

from .brain import AgentBrain
from .config import JarvisConfig
from .memory import ConversationMemory
from .tools import build_registry
from .voice import SpeechServiceError, VoiceEngine

logger = logging.getLogger(__name__)


class JarvisAgent:
    def __init__(self, config: Optional[JarvisConfig] = None) -> None:
        self.config = config or JarvisConfig.load()
        self.memory = ConversationMemory(self.config.memory_file)
        self.registry = build_registry(self.memory)
        self.brain = AgentBrain(self.config, self.memory, self.registry)
        self.voice = VoiceEngine(self.config)

        self._running = False
        self._active = False  # True after wake word detected
        self._stop_event = threading.Event()

        # UI callbacks (set by GUI/CLI)
        self.on_listening: Optional[Callable[[str], None]] = None
        self.on_user: Optional[Callable[[str], None]] = None
        self.on_speaking: Optional[Callable[[str], None]] = None
        self.on_response: Optional[Callable[[str], None]] = None

        signal.signal(signal.SIGINT, self._handle_sigint)

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        self._running = True
        self._stop_event.clear()
        self._emit("listening", f"Say '{self.config.wake_word}' to wake me up.")

        greeting = f"Hello {self.config.user_name}. I am {self.config.assistant_name}."
        self._speak(greeting)

        while self._running:
            try:
                if not self._active:
                    self._emit("listening", f"Waiting for wake word '{self.config.wake_word}'...")
                    command = self.voice.listen_wake_word(self._stop_event)
                    if not self._running:
                        break
                    self._active = True
                    if not command:
                        self._emit("listening", "I'm listening.")
                        self._speak("Yes?")
                        continue
                else:
                    command = self.voice.listen_command(self._stop_event)
            except SpeechServiceError as exc:
                self._emit("listening", str(exc))
                continue
            if not command:
                self._speak("I didn't catch that. Say it again, or say the wake word to reset.")
                self._active = False
                continue

            self._emit("user", command)

            response, should_exit = self.brain.think(command)
            self._emit("response", response)

            if should_exit:
                self._speak(response)
                break

            self._speak(response)
            self._emit("listening", "I'm listening for your next question.")

        self._emit("listening", "Goodbye.")

    def stop(self) -> None:
        self._running = False
        self._stop_event.set()
        self.voice.stop()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _speak(self, text: str) -> None:
        self._emit("speaking", text)
        self.voice.speak(text)
        if self.voice._speak_thread:
            self.voice._speak_thread.join()
        if self.voice.speech_error:
            self._emit("listening", self.voice.speech_error)

    def _emit(self, event: str, text: str) -> None:
        cb = {
            "listening": self.on_listening,
            "user": self.on_user,
            "speaking": self.on_speaking,
            "response": self.on_response,
        }.get(event)
        if cb:
            try:
                cb(text)
            except Exception:
                logger.exception("Agent event callback failed: %s", event)
        print(f"[{event}] {text}")

    def _handle_sigint(self, signum, frame) -> None:  # noqa: ARG002
        self.stop()
        sys.exit(0)
