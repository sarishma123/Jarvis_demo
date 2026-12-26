# DARVIS

DARVIS is a Windows desktop voice assistant with a voice-and-text chat interface, wake-word mode, speech output, conversation history, and tools for common tasks.

## Run it

From the project folder, create and activate the virtual environment, install the dependencies, then start the desktop app:

```powershell
py -m venv jarvis_env
.\jarvis_env\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python .\jarvis.py --gui
```

If `jarvis_env` already exists, activate it rather than creating it again. In VS Code, select `jarvis_env\Scripts\python.exe` as the Python interpreter.

The desktop app uses tap-to-speak and also accepts typed messages. To run the hands-free wake-word loop instead:

```powershell
python .\jarvis.py
```

Say the configured wake word, followed by a request. DARVIS also accepts a follow-up request without repeating the wake word.

## Configure natural conversation

Without a language-model endpoint, DARVIS uses built-in intent handling for its supported tools. To enable open-ended conversation, copy `.env.example` to `.env` and configure an OpenAI-compatible Chat Completions endpoint that supports tool calls:

```dotenv
LLM_ENABLED=true
LLM_BASE_URL=https://your-provider.example/v1
LLM_API_KEY=your-provider-api-key
LLM_MODEL=your-model-name
```

Keep `.env` private; it is excluded from Git. DARVIS sends configured model requests to that endpoint. Speech recognition uses Google's SpeechRecognition service, and speech synthesis uses Edge TTS, so voice features require an internet connection.

## Available configuration

See [.env.example](./.env.example) for assistant identity, wake word, speech language, voice, and model settings. Conversation history and remembered facts are stored in `memory.json`.
