# A.E.G.I.S.

**Artificially Enhanced Guidance and Intelligent Support** (version 2.0)

A voice-first personal assistant for Windows. Claude (Anthropic) is the cloud model, Ollama/Qwen is the local model and the offline fallback. The Android app is not part of this package yet.

## What it does
- **Offline wake word:** say "Hey Jarvis". The backend listens with openWakeWord on your PC; audio never leaves the computer. The browser speech service opens only after the wake word.
- **Voice and chat:** streaming answers spoken from the first phrase, hands-free follow-up listening, Local / Online / Hybrid modes.
- **Claude with web search:** answers that need current facts show their sources.
- **Memory:** "Remember that ...", "What do you remember about me", "Forget ...".
- **Tasks and notes:** "Add a task to buy milk tomorrow at 5 pm", "What are my tasks", "Mark buy milk done", "Take a note that the exam is on Friday".
- **Calendar and reminders** by voice, **PC control** (allow-listed apps, websites, volume, lock).
- **Accounts:** email and password, stored on this PC (scrypt hashes, signed tokens). Each device gets an ID.
- **Safety:** sensitive actions (lock, forget, delete) ask "yes or no" first. Every action is logged. Each answer is labelled "Local only" or "Sent to Claude (online)".
- **Privacy controls:** turn chat history off, delete all history, see what is sent online.
- **Measured performance:** p50/p95 latency per route in Settings.
- **Sync API** for the future Android app (last-writer-wins, conflicts reported).

## First-time setup (Windows PowerShell)
1. Install Python 3.12, Node.js, and (for Local/Hybrid) Ollama, then `ollama pull qwen2.5:3b`.
2. Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY=...` (get it at console.anthropic.com). The API needs paid credits. The default `claude-haiku-5-5` is the cheapest model; web search is billed per search.
3. Run `.\setup.ps1`. It creates the virtual environment, installs the backend, the wake-word packages and the frontend.
4. Run `.\start-backend.ps1` and `.\start-frontend.ps1` in two windows. Open http://localhost:5173 in Chrome or Edge.
5. Create your account on the first screen. Turn on **Wake word**, allow the microphone, and say "Hey Jarvis".

If the wake-word packages fail to install, run `.\.venv\Scripts\pip install -r backend\requirements-wake.txt` and read the error. Without them the app still works, using the older mode that listens for "Aegis" in the browser transcript (that mode sends audio to the browser's speech service).

## AI modes
- **Hybrid (default):** Claude first. After 6 s without a first word, or on an error, it uses Qwen, and retries Claude after 60 s.
- **Online:** Claude only. **Local:** Qwen only, works without internet.

## Settings (.env)
| Setting | Default |
|---|---|
| `ANTHROPIC_API_KEY` | empty |
| `ANTHROPIC_MODEL` | `claude-haiku-5-5` |
| `CLAUDE_WEB_SEARCH_MAX_USES` | 2 |
| `OLLAMA_MODEL` | `qwen2.5:3b` |
| `DEFAULT_AI_MODE` | `hybrid` |
| `AEGIS_REQUIRE_AUTH` | `true` (false = no login, one local user) |
| `WAKE_WORD_ENABLED`, `WAKE_WORD_MODEL`, `WAKE_WORD_THRESHOLD` | on, `hey_jarvis`, 0.5 |
| `WAKE_INPUT_DEVICE` | system default microphone |

Wake word triggers too often: raise the threshold to 0.6-0.7. Misses you: lower it to 0.4.

## Tests and evaluation
    cd backend
    ..\.venv\Scripts\python.exe -m pytest tests -q
    ..\.venv\Scripts\python.exe diagnose.py        # checks Claude, Ollama, microphone
    ..\.venv\Scripts\python.exe eval_latency.py    # writes data\eval_results.csv

## API (all under `/api`, token required unless auth is off)
`auth/register|login|me`, `chat/`, `chat/conversations`, `wake/status|enable|pause|wait`, `tasks`, `notes`, `sync/changes|push`, `settings`, `actions`, `metrics/evaluation`, `automation/execute`, `system/status`. Docs: http://127.0.0.1:8000/docs

## Privacy
- Data is in `backend/data/aegis_memory.db` on your PC. Keep `backend/data/secret.key` private.
- Online and Hybrid mode send your message, recent messages, and your saved notes, tasks and events to Claude. Local mode and direct commands stay on the PC.
- Automation uses a fixed allow-list; it never runs arbitrary shell commands.

## Not done yet
Android app and its sync client, Windows-service wake word (it runs while the backend runs), a custom "Aegis" wake model (openWakeWord ships "hey jarvis").
