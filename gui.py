"""DARVIS desktop voice and chat interface."""

from __future__ import annotations

import logging
import threading

import customtkinter as ctk

from core import JarvisAgent, JarvisConfig

logger = logging.getLogger(__name__)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG = "#0b1020"
PANEL = "#121a2b"
PANEL_ALT = "#182338"
ACCENT = "#74e0c1"
TEXT = "#edf2fb"
MUTED = "#94a3b8"


class DARVISGUI(ctk.CTk):
    def __init__(self, debug: bool = False) -> None:
        super().__init__()
        self.debug = debug
        if debug:
            logging.basicConfig(level=logging.DEBUG)

        self.config = JarvisConfig.load()
        self.agent = JarvisAgent(self.config)
        self._busy = False
        self._closing = False
        self._speak_replies = ctk.BooleanVar(value=True)

        self.title(f"{self.config.assistant_name} | Voice assistant")
        self.geometry("1060x760")
        self.minsize(840, 620)
        self.configure(fg_color=BG)

        self._build_ui()
        self._append_message(
            self.config.assistant_name,
            f"Hi {self.config.user_name}. I'm ready. Ask me by voice or type a message.",
        )
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=28, pady=(24, 16))
        header.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            header,
            text=self.config.assistant_name,
            font=("Segoe UI", 28, "bold"),
            text_color=TEXT,
        )
        title.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header,
            text="PERSONAL VOICE ASSISTANT",
            font=("Segoe UI", 11, "bold"),
            text_color=MUTED,
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.status = ctk.CTkLabel(
            header,
            text="●  READY",
            font=("Segoe UI", 12, "bold"),
            text_color=ACCENT,
            fg_color=PANEL,
            corner_radius=18,
            padx=16,
            pady=9,
        )
        self.status.grid(row=0, column=1, rowspan=2, sticky="e")

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=1, column=0, sticky="nsew", padx=28, pady=(0, 18))
        content.grid_columnconfigure(0, weight=1)
        content.grid_columnconfigure(1, minsize=245)
        content.grid_rowconfigure(0, weight=1)

        chat = ctk.CTkFrame(content, fg_color=PANEL, corner_radius=18)
        chat.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        chat.grid_columnconfigure(0, weight=1)
        chat.grid_rowconfigure(1, weight=1)

        chat_header = ctk.CTkFrame(chat, fg_color="transparent")
        chat_header.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 10))
        chat_header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            chat_header,
            text="Conversation",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT,
        ).grid(row=0, column=0, sticky="w")
        self.clear_button = ctk.CTkButton(
            chat_header,
            text="Clear",
            width=64,
            height=30,
            fg_color=PANEL_ALT,
            hover_color="#26334a",
            text_color=MUTED,
            command=self._clear_conversation,
        )
        self.clear_button.grid(row=0, column=1, sticky="e")

        self.chatbox = ctk.CTkTextbox(
            chat,
            corner_radius=12,
            fg_color="#0e1625",
            text_color=TEXT,
            font=("Segoe UI", 14),
            wrap="word",
            activate_scrollbars=True,
        )
        self.chatbox.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        self.chatbox.configure(state="disabled")

        composer = ctk.CTkFrame(chat, fg_color="transparent")
        composer.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 16))
        composer.grid_columnconfigure(0, weight=1)
        self.message_entry = ctk.CTkEntry(
            composer,
            height=44,
            corner_radius=12,
            fg_color=PANEL_ALT,
            border_color="#26334a",
            text_color=TEXT,
            placeholder_text="Type a message or use the microphone...",
            placeholder_text_color=MUTED,
            font=("Segoe UI", 13),
        )
        self.message_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.message_entry.bind("<Return>", self._on_send)
        self.send_button = ctk.CTkButton(
            composer,
            text="Send",
            width=76,
            height=44,
            corner_radius=12,
            fg_color=ACCENT,
            hover_color="#5fc9aa",
            text_color="#07130f",
            font=("Segoe UI", 13, "bold"),
            command=self._on_send,
        )
        self.send_button.grid(row=0, column=1)

        sidebar = ctk.CTkFrame(content, fg_color=PANEL, corner_radius=18)
        sidebar.grid(row=0, column=1, sticky="nsew")
        sidebar.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            sidebar,
            text="VOICE SESSION",
            font=("Segoe UI", 12, "bold"),
            text_color=MUTED,
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(20, 12))

        self.mic_button = ctk.CTkButton(
            sidebar,
            text="Start speaking",
            height=48,
            corner_radius=14,
            fg_color=ACCENT,
            hover_color="#5fc9aa",
            text_color="#07130f",
            font=("Segoe UI", 14, "bold"),
            command=self._on_mic,
        )
        self.mic_button.grid(row=1, column=0, sticky="ew", padx=18)

        ctk.CTkSwitch(
            sidebar,
            text="Speak responses",
            variable=self._speak_replies,
            onvalue=True,
            offvalue=False,
            progress_color=ACCENT,
            text_color=TEXT,
            font=("Segoe UI", 12),
        ).grid(row=2, column=0, sticky="w", padx=18, pady=(16, 22))

        ctk.CTkLabel(
            sidebar,
            text="CAPABILITIES",
            font=("Segoe UI", 12, "bold"),
            text_color=MUTED,
        ).grid(row=3, column=0, sticky="w", padx=18, pady=(0, 10))
        capabilities = (
            "Natural conversation" if self.config.llm_enabled and self.config.llm_base_url
            else "Built-in command understanding",
            "Open apps and websites",
            "Web search and calculations",
            "Remember useful facts",
        )
        for row, item in enumerate(capabilities, start=4):
            ctk.CTkLabel(
                sidebar,
                text=f"  •  {item}",
                font=("Segoe UI", 12),
                text_color=TEXT,
                anchor="w",
            ).grid(row=row, column=0, sticky="ew", padx=18, pady=5)

        ctk.CTkFrame(sidebar, height=1, fg_color="#26334a").grid(
            row=8, column=0, sticky="ew", padx=18, pady=(18, 14)
        )
        mode = (
            "Connected LLM"
            if self.config.llm_enabled and self.config.llm_base_url
            else "Built-in mode"
        )
        ctk.CTkLabel(
            sidebar,
            text=f"Reasoning  ·  {mode}",
            font=("Segoe UI", 11),
            text_color=MUTED,
            anchor="w",
        ).grid(row=9, column=0, sticky="ew", padx=18)
        ctk.CTkLabel(
            sidebar,
            text="Speech recognition  ·  Google\nVoice synthesis  ·  Edge TTS",
            font=("Segoe UI", 11),
            text_color=MUTED,
            justify="left",
            anchor="w",
        ).grid(row=10, column=0, sticky="ew", padx=18, pady=(8, 18))

        footer = ctk.CTkLabel(
            self,
            text="Speech recognition and voice playback require an internet connection.",
            font=("Segoe UI", 11),
            text_color=MUTED,
        )
        footer.grid(row=2, column=0, sticky="w", padx=30, pady=(0, 18))

    def _append_message(self, sender: str, text: str) -> None:
        self.chatbox.configure(state="normal")
        self.chatbox.insert("end", f"{sender}\n{text}\n\n")
        self.chatbox.see("end")
        self.chatbox.configure(state="disabled")

    def _set_status(self, text: str, color: str = ACCENT) -> None:
        if not self._closing:
            self.status.configure(text=f"●  {text.upper()}", text_color=color)

    def _post(self, delay_ms: int, callback, *args) -> None:
        if self._closing:
            return
        try:
            self.after(delay_ms, callback, *args)
        except RuntimeError:
            logger.debug("Skipped a UI update after the window closed")

    def _set_busy(self, busy: bool, result_status: str | None = None) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.mic_button.configure(state=state)
        self.send_button.configure(state=state)
        self.message_entry.configure(state=state)
        self.clear_button.configure(state=state)
        if not busy and not self._closing:
            self._set_status(result_status or "Ready", "#ef7d7d" if result_status else ACCENT)

    def _dispatch(self, command: str | None = None, use_microphone: bool = False) -> None:
        if self._busy or self._closing:
            return
        self._set_busy(True)
        should_speak = use_microphone or self._speak_replies.get()
        threading.Thread(
            target=self._run_request,
            args=(command, use_microphone, should_speak),
            daemon=True,
        ).start()

    def _run_request(
        self, command: str | None, use_microphone: bool, should_speak: bool
    ) -> None:
        result_status = None
        try:
            if use_microphone:
                self._post(0, self._set_status, "Listening", ACCENT)
                command = self.agent.voice.listen_command()
            if not command:
                self._post(
                    0,
                    self._append_message,
                    self.config.assistant_name,
                    "I didn't catch that. Please try again.",
                )
                return

            self._post(0, self._append_message, self.config.user_name, command)
            self._post(0, self._set_status, "Thinking", "#f4c96b")
            response, should_exit = self.agent.brain.think(command)
            self._post(0, self._append_message, self.config.assistant_name, response)
            if should_speak:
                self._post(0, self._set_status, "Speaking", ACCENT)
                self.agent.voice.speak(response)
                speech_thread = self.agent.voice._speak_thread
                if speech_thread:
                    speech_thread.join()
                if self.agent.voice.speech_error:
                    result_status = "Speech output unavailable"
            if should_exit:
                self._post(1200, self._on_close)
        except Exception as exc:
            logger.exception("Voice assistant request failed")
            result_status = "Something went wrong"
            self._post(
                0,
                self._append_message,
                self.config.assistant_name,
                f"That request failed: {exc}",
            )
        finally:
            self._post(0, self._set_busy, False, result_status)

    def _on_mic(self) -> None:
        self._dispatch(use_microphone=True)

    def _on_send(self, _event=None) -> None:
        command = self.message_entry.get().strip()
        if not command or self._busy:
            return
        self.message_entry.delete(0, "end")
        self._dispatch(command=command)

    def _clear_conversation(self) -> None:
        if self._busy:
            return
        self.agent.memory.clear_history()
        self.chatbox.configure(state="normal")
        self.chatbox.delete("1.0", "end")
        self.chatbox.configure(state="disabled")
        self._append_message(
            self.config.assistant_name,
            f"Conversation cleared. What would you like to do, {self.config.user_name}?",
        )

    def _on_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.agent.stop()
        self.destroy()

    def run(self) -> None:
        self.mainloop()


def main(debug: bool = False) -> None:
    app = DARVISGUI(debug=debug)
    app.run()
