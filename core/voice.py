"""Voice engine: VAD-based listening, wake-word detection, interruptible TTS."""

from __future__ import annotations

import asyncio
import audioop
import logging
import os
import re
import tempfile
import threading
import wave
from collections import deque

import edge_tts
import pyaudio
import speech_recognition as sr
from playsound import playsound

from .config import JarvisConfig

CHUNK = 1024
FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 16000

SPEECH_CHUNKS_TO_START = 3     # consecutive loud chunks to start recording
SILENCE_CHUNKS_TO_END = 4      # consecutive quiet chunks to treat as pause

logger = logging.getLogger(__name__)


class SpeechServiceError(RuntimeError):
    """Raised when the configured speech-recognition service is unavailable."""


class VoiceEngine:
    def __init__(self, config: JarvisConfig) -> None:
        self.config = config
        self._recognizer = sr.Recognizer()
        self._recognizer.energy_threshold = config.energy_threshold
        self._recognizer.dynamic_energy_threshold = False
        self._recognizer.pause_threshold = config.pause_threshold

        self.interrupt_event = threading.Event()
        self._speak_thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._speech_error: str | None = None

    @property
    def speech_error(self) -> str | None:
        return self._speech_error

    # ------------------------------------------------------------------ #
    # TTS
    # ------------------------------------------------------------------ #
    def speak(self, text: str) -> None:
        if not text or self.interrupt_event.is_set():
            self.interrupt_event.clear()
            return
        with self._lock:
            self._speech_error = None
            self._speak_thread = threading.Thread(
                target=self._speak_thread_fn, args=(text,), daemon=True
            )
            self._speak_thread.start()

    def stop(self) -> None:
        """Abort any in-progress utterance (barge-in support)."""
        self.interrupt_event.set()

    def _speak_thread_fn(self, text: str) -> None:
        filename = None
        try:
            if self.interrupt_event.is_set():
                return
            filename = self._synthesize(text)
            if self.interrupt_event.is_set():
                return
            playsound(filename)
        except Exception:
            logger.exception("Speech synthesis or playback failed")
            self._speech_error = "Speech output is unavailable."
        finally:
            if filename and os.path.exists(filename):
                try:
                    os.remove(filename)
                except OSError:
                    pass
            self.interrupt_event.clear()

    def _synthesize(self, text: str) -> str:
        fd, filename = tempfile.mkstemp(suffix=".mp3")
        os.close(fd)

        async def _generate() -> None:
            communicate = edge_tts.Communicate(
                text=text,
                voice=self.config.tts_voice,
                rate=self.config.tts_rate,
            )
            await communicate.save(filename)

        asyncio.run(_generate())
        return filename

    # ------------------------------------------------------------------ #
    # STT / VAD
    # ------------------------------------------------------------------ #
    def _rms(self, frame: bytes) -> int:
        return audioop.rms(frame, 2)

    def _open_stream(self):
        audio = pyaudio.PyAudio()
        stream = audio.open(
            format=FORMAT,
            channels=CHANNELS,
            rate=RATE,
            input=True,
            frames_per_buffer=CHUNK,
        )
        return audio, stream

    def _record_utterance(
        self, stop_event: threading.Event | None = None
    ) -> bytes | None:
        """Record a single utterance using energy VAD. Returns raw PCM or None."""
        audio, stream = self._open_stream()
        frames: list[bytes] = []
        silent_chunks = 0
        speech_chunks = 0
        started = False
        max_chunks = int(self.config.phrase_timeout * RATE / CHUNK)

        try:
            for _ in range(max_chunks):
                if self.interrupt_event.is_set() or (
                    stop_event is not None and stop_event.is_set()
                ):
                    return None
                try:
                    frame = stream.read(CHUNK, exception_on_overflow=False)
                except OSError:
                    break
                energy = self._rms(frame)
                is_loud = energy > self.config.energy_threshold

                if not started:
                    if is_loud:
                        speech_chunks += 1
                        if speech_chunks >= SPEECH_CHUNKS_TO_START:
                            started = True
                            frames.extend([frame])
                    else:
                        speech_chunks = 0
                else:
                    frames.append(frame)
                    if is_loud:
                        silent_chunks = 0
                    else:
                        silent_chunks += 1
                        if silent_chunks >= SILENCE_CHUNKS_TO_END:
                            break
        finally:
            try:
                stream.stop_stream()
                stream.close()
            except OSError:
                pass
            audio.terminate()

        if not frames:
            return None
        return b"".join(frames)

    def _transcribe(self, pcm: bytes) -> str:
        audio_data = sr.AudioData(pcm, RATE, 2)
        try:
            text = self._recognizer.recognize_google(
                audio_data, language=self.config.stt_language
            )
            return str(text).lower()
        except sr.UnknownValueError:
            return ""
        except sr.RequestError as exc:
            raise SpeechServiceError(
                "Speech recognition is unavailable. Check your internet connection."
            ) from exc

    def listen_wake_word(
        self, stop_event: threading.Event | None = None
    ) -> str:
        """Wait for the wake word and return any command spoken after it."""
        while stop_event is None or not stop_event.is_set():
            pcm = self._record_utterance(stop_event)
            if pcm is None:
                continue
            text = self._transcribe(pcm)
            match = re.search(re.escape(self.config.wake_word), text) if text else None
            if match:
                return text[match.end():].strip(" ,.!?")
        return ""

    def listen_command(self, stop_event: threading.Event | None = None) -> str:
        """Record and transcribe a single command utterance."""
        pcm = self._record_utterance(stop_event)
        if pcm is None:
            return ""
        return self._transcribe(pcm)
