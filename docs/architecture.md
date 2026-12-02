# A.E.G.I.S. Architecture

## Implemented desktop MVP

```text
React + TypeScript (Vite)
        |
        | HTTP / JSON
        v
FastAPI backend
  |       |        |
  |       |        +--> allow-listed desktop automation
  |       |
  |       +--> SQLite conversation history
  |
  +--> AI orchestrator
          |-- Online: Gemini Interactions API
          +-- Local: Ollama / Qwen 2.5 3B
```

## Provider routing

- `local`: call Ollama only.
- `online`: call Gemini only and surface errors if unavailable.
- `hybrid`: try Gemini first; fall back to Ollama when Gemini is not configured or fails.

The local SQLite database is the application's conversation source of truth. Recent messages are sent as structured Interactions API steps to Gemini with `store=false`; A.E.G.I.S. does not rely on Gemini's server-side conversation storage.

## Voice path in the current MVP

```text
Browser microphone -> browser SpeechRecognition -> FastAPI -> Gemini or Qwen
                                                        |
Browser SpeechSynthesis <- assistant text response <---+
```

The browser recognition service is not guaranteed to be offline and its accuracy varies by browser, language, microphone, and network. Browser TTS voice selection is best-effort.

## Planned real-time voice path

```text
Browser / Android microphone
       | audio stream
       v
Gemini Live API session <--> A.E.G.I.S. tool and memory gateway
       |
       +--> audio response stream -> device audio output
```

Gemini Live is not wired into this MVP yet. A production client-to-server Live API integration should use short-lived/ephemeral credentials where supported rather than exposing the permanent API key in the browser.

## Planned Android architecture

Android app (Kotlin + Jetpack Compose) will communicate with the same backend through authenticated API endpoints. Android is not included as a working application in this package yet.

## Security boundaries

- API keys stay in the backend `.env`.
- AI text is never passed to a shell.
- Desktop automation is a separate API with a fixed app allow-list and URL scheme validation.
- Any future file modification, message sending, account action, or destructive operation must require explicit confirmation and be logged.
