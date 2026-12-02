# A.E.G.I.S.

**Artificially Enhanced Guidance and Intelligent Support**

A.E.G.I.S. is a modular, voice-first personal AI assistant. This source package contains the working Windows/laptop web application and FastAPI backend, with Gemini as the primary cloud model and Ollama/Qwen as the local provider and hybrid fallback.

## Current implementation in this package

- React + TypeScript + Vite friendly dashboard.
- Chat, selectable Local / Online / Hybrid AI modes.
- Gemini Interactions API integration (`gemini-3.8-flash` by default).
- Ollama integration (`qwen2.5:3b` by default).
- Hybrid routing: try Gemini first, then fall back to local Qwen.
- SQLite conversation storage, history list, restore, and delete.
- Browser speech recognition and browser text-to-speech with a live microphone visualizer and hands-free retry loop.
- Allow-listed Windows application launching and HTTP(S) website opening through a separate automation API.
- API status endpoint to check Gemini configuration and Ollama availability.

## Project status and limitations

This is a **desktop/laptop MVP**, not yet the complete cross-platform product. The Android companion app, Gemini Live real-time audio streaming, a true background wake-word service, long-term personal-fact memory, and LLM-driven automation tool calling still need implementation and device testing. The current browser voice input uses the browser's SpeechRecognition API; recognition quality and language support depend on the browser and device. The current TTS uses installed browser voices and does not guarantee a male voice on every computer.

## Quick start (Windows PowerShell)

### 1. Requirements

- Windows 10/11
- Python 3.12 recommended
- Node.js and npm
- An internet connection for Gemini API calls
- Ollama installed only if you want Local mode or offline fallback

### 2. Prepare the backend

From the project root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
Copy-Item .env.example .env
```

Open the root `.env` file and add your Gemini API key:

```dotenv
GEMINI_API_KEY=your_real_key_here
```

Get a key from [Google AI Studio](https://aistudio.google.com/api-keys). Keep the key in `.env`; never put it in React code or commit it to GitHub.

Start the backend:

```powershell
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Keep this terminal open. API docs: http://127.0.0.1:8000/docs

### 3. Prepare the frontend

Open a second terminal at the project root:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173.

### 4. AI modes

- **Hybrid (default):** Gemini first; if the key, network, quota, or Gemini service is unavailable, A.E.G.I.S. tries local Qwen.
- **Online:** Gemini only. It reports an error rather than silently switching providers.
- **Local:** Ollama/Qwen only. It works without an internet connection once Ollama and the model are installed.

To use local mode, install Ollama and download the model once:

```powershell
ollama pull qwen2.5:3b
```

The project keeps Ollama models wherever your Ollama `OLLAMA_MODELS` setting points. A.E.G.I.S. does not download models automatically.

## Daily startup

1. Start the Ollama desktop app if using Local or Hybrid fallback.
2. Start FastAPI in `backend`.
3. Start Vite in `frontend`.
4. Open http://localhost:5173.

## Configuration

See `.env.example`. The main settings are:

| Setting | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | empty | Gemini API key (backend only) |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Cloud text model |
| `GEMINI_THINKING_LEVEL` | `low` | Lower-latency reasoning setting |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama server address |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Local model |
| `DEFAULT_AI_MODE` | `hybrid` | Initial routing mode |

## API endpoints

- `GET /health` — backend health.
- `GET /api/system/status` — Gemini key configuration and Ollama/model availability.
- `POST /api/chat/` — chat with selected provider mode and conversation ID.
- `GET /api/chat/conversations` — list saved conversations.
- `GET /api/chat/conversations/{id}/messages` — read a conversation.
- `DELETE /api/chat/conversations/{id}` — delete a conversation.
- `POST /api/automation/execute` — run one allow-listed desktop action.

## Data and privacy

- Conversation messages are saved in `backend/data/aegis_memory.db` on your computer.
- The Gemini request sends the recent conversation history needed for context. The Interactions API request sets `store=false`, so this app does not ask Gemini to persist a second server-side interaction record. Google API processing and free/paid tier data-use policies still apply; do not send passwords, API keys, or highly sensitive material.
- For local-only conversations, text is sent to the local Ollama server.
- The Gemini API key is read only by the backend from `.env`.
- Automation supports a fixed allow-list of apps and HTTP(S) website URLs. It does not execute arbitrary shell commands.

## Development roadmap

See [docs/roadmap.md](docs/roadmap.md) and [docs/architecture.md](docs/architecture.md).
