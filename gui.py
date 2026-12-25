"""DARVIS desktop GUI backed by the professional voice agent."""

from __future__ import annotations

import logging
import threading

import customtkinter as ctk

from core import JarvisAgent, JarvisConfig

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class DARVISGUI(ctk.CTk):
    def __init__(self, debug: bool = False) -> None:
        super().__init__()
        self.debug = debug
        if debug:
            logging.basicConfig(level=logging.DEBUG)

        self.config = JarvisConfig.load()
        self.agent = JarvisAgent(self.config)

        # Wire UI callbacks (marshal to main thread)
        self.agent.on_listening = lambda t: self.after(0, self.set_status, t)
        self.agent.on_user = lambda t: self.after(0, self.add_user, t)
        self.agent.on_speaking = lambda t: self.after(0, self.add_darvis, t)
        self.agent.on_response = lambda t: self.after(0, self.add_darvis, t)

        self.title(f"{self.config.assistant_name} AI Assistant")
        self.geometry("640x820")
        self.configure(fg_color="#0b0c10")

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------ #
    # UI
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        self.header = ctk.CTkLabel(
            self,
            text=f"⚡ {self.config.assistant_name}",
            font=("Segoe UI", 32, "bold"),
            text_color="#7B2CBF",
        )
        self.header.pack(pady=(30, 10))

        self.sub = ctk.CTkLabel(
            self,
            text=f"Hello {self.config.user_name}",
            font=("Segoe UI", 18),
            text_color="white",
        )
        self.sub.pack()

        self.status = ctk.CTkLabel(
            self,
            text="Initializing...",
            font=("Segoe UI", 14),
            text_color="#9D4EDD",
        )
        self.status.pack(pady=(10, 20))

        self.chatbox = ctk.CTkTextbox(
            self,
            width=540,
            height=420,
            corner_radius=16,
            fg_color="#12121c",
            text_color="#e8e8ea",
            font=("Consolas", 14),
        )
        self.chatbox.pack(pady=10, padx=30)
        self.add_darvis(f"Hello {self.config.user_name}! I'm {self.config.assistant_name}. Say my name to begin.")

        self.btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.btn_frame.pack(pady=20)

        self.mic_btn = ctk.CTkButton(
            self.btn_frame,
            text="🎤 Speak",
            width=200,
            height=56,
            corner_radius=28,
            fg_color="#7B2CBF",
            hover_color="#9D4EDD",
            font=("Segoe UI", 16, "bold"),
            command=self._on_mic,
        )
        self.mic_btn.pack(side="left", padx=10)

        self.quit_btn = ctk.CTkButton(
            self.btn_frame,
            text="❌ Exit",
            width=120,
            height=56,
            corner_radius=28,
            fg_color="#2b2d3a",
            hover_color="#3a3d4c",
            font=("Segoe UI", 14, "bold"),
            command=self._on_close,
        )
        self.quit_btn.pack(side="left", padx=10)

    def set_status(self, text: str) -> None:
        self.status.configure(text=text)

    def add_user(self, text: str) -> None:
        self.chatbox.insert("end", f"\n🧑 {self.config.user_name}: {text}\n")
        self.chatbox.see("end")

    def add_darvis(self, text: str) -> None:
        self.chatbox.insert("end", f"\n⚡ {self.config.assistant_name}: {text}\n")
        self.chatbox.see("end")

    def append(self, sender: str, text: str) -> None:
        self.chatbox.insert("end", f"\n{sender}: {text}\n")
        self.chatbox.see("end")

    # ------------------------------------------------------------------ #
    # Actions
    # ------------------------------------------------------------------ #
    def _on_mic(self) -> None:
        if self.agent._active:
            # barge-in: interrupt current speech and feed a command
            self.agent.voice.stop()
            return
        self.mic_btn.configure(state="disabled")
        self.set_status("Listening...")
        threading.Thread(target=self._listen_once, daemon=True).start()

    def _listen_once(self) -> None:
        command = self.agent.voice.listen_command()
        self.after(0, lambda: self.mic_btn.configure(state="normal"))
        if not command:
            self.after(0, self.set_status, "I didn't hear anything.")
            self.after(0, self.add_darvis, "I didn't catch that. Try again.")
            return
        self.after(0, self.add_user, command)
        response, should_exit = self.agent.brain.think(command)
        self.after(0, self.add_darvis, response)
        self.agent.voice.speak(response)
        if should_exit:
            self.after(1500, self._on_close)

    def _on_close(self) -> None:
        self.agent.stop()
        self.destroy()

    def run(self) -> None:
        agent_thread = threading.Thread(target=self.agent.run, daemon=True)
        agent_thread.start()
        self.mainloop()


def main(debug: bool = False) -> None:
    app = DARVISGUI(debug=debug)
    app.run()
