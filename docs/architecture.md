# Architecture and design

## Dependencies
FastAPI, Uvicorn, Pydantic, SQLAlchemy, SQLite, httpx, psutil, NumPy, sounddevice, faster-whisper, Windows SAPI (pywin32);
React, TypeScript, Vite, Framer Motion, Lucide. SciPy is not needed: the detector uses only NumPy.

## System
```mermaid
flowchart LR
  subgraph Laptop
    Login[Windows login] --> Agent[Background agent: clap detector]
    Agent -- starts --> API
    Agent -- "HTTP + token (127.0.0.1)" --> API[FastAPI]
    Agent -- opens/focuses --> UI[React dashboard]
    UI <-- "REST + WebSocket" --> API
    API --> Orch[Orchestrator]
    Orch --> Intent[Intent rules]
    Orch --> Auto[Allow-listed actions]
    Orch --> DB[(SQLite)]
    API --> Voice[faster-whisper / SAPI]
    Orch --> Ollama
  end
  Orch -- text only --> OpenAI[(OpenAI API)]
```

## Double-clap activation
```mermaid
sequenceDiagram
  participant M as Microphone
  participant A as Agent
  participant S as Server
  participant D as Dashboard
  M->>A: 20 ms audio blocks (memory only)
  A->>A: onset, short decay, broadband, gap 0.15-0.8 s, no third bang
  A->>S: POST /api/activation/trigger
  S->>S: refuse if disabled or busy
  S->>M: record command until silence
  S-->>A: open
  A->>D: open or bring to front
  S-->>D: LISTENING, PROCESSING, THINKING, SPEAKING, STANDBY
```
A lock on port 8766 prevents duplicate agents. A failed microphone is retried every 3 seconds.

## AI orchestration
```mermaid
flowchart TD
  T[Text] --> I{Intent rule?}
  I -- yes --> F[Python function or approved action]
  I -- no --> M{Mode}
  M -- online --> O[OpenAI]
  M -- local --> L[Ollama]
  M -- hybrid --> O
  O -- "network, timeout, 429, 5xx, no key (before any text)" --> L
```
A rejected key or unknown model is reported, not hidden by fallback. If no rule matches a command-like sentence, OpenAI may name one action from a fixed list (`ai_intent.py`).
The name and arguments are validated, and sending, deleting and locking still need the user's confirmation.
In Local mode this step is skipped.
Replies stream, and each finished sentence is spoken while the rest is still being generated.

## Database
```mermaid
erDiagram
  users ||--o{ devices : has
  users ||--o{ conversations : owns
  conversations ||--o{ messages : contains
  users ||--o{ tasks : owns
  users ||--o{ notes : owns
  users ||--o{ preferences : has
  users ||--o{ action_logs : has
  devices ||--o{ action_logs : records
  users { int user_id PK
          string email UK
          string password_hash "nullable"
          datetime created_at }
  devices { int device_id PK
            int user_id FK
            string device_type
            datetime last_seen }
  conversations { int conversation_id PK
                  int user_id FK
                  string title
                  datetime created_at }
  messages { int message_id PK
             int conversation_id FK
             string role
             text content
             string provider
             datetime created_at }
  tasks { int task_id PK
          int user_id FK
          string title
          datetime due_at
          string status
          string priority
          datetime reminded_at
          datetime updated_at }
  notes { int note_id PK
          int user_id FK
          string title
          text content
          string category
          datetime created_at
          datetime updated_at }
  preferences { int preference_id PK
                int user_id FK
                string key
                text value }
  action_logs { int log_id PK
                int user_id FK
                int device_id FK
                string action_name
                string status
                datetime created_at }
  activation_settings { int setting_id PK
                        float sensitivity
                        float minimum_interval
                        float maximum_interval
                        bool enabled
                        bool noise_filter
                        string microphone_device }
```
Migrations: versioned SQL in `database.py`, tracked with `PRAGMA user_version`.

## Main classes
```mermaid
classDiagram
  Assistant --> Orchestrator
  Assistant --> Speaker
  Assistant --> WhisperSTT
  Assistant --> Hub
  Orchestrator --> Context
  Orchestrator --> Pending
  Orchestrator --> Intent
  DoubleClapDetector --> ClapConfig
```

## API
All `/api` routes need the `X-Aegis-Token` header. Interactive docs: http://127.0.0.1:8765/docs

| Method and path | Purpose |
|---|---|
| GET /health | Liveness (public) |
| WS /ws | Events; first message is the token |
| POST /api/chat, /chat/confirm, /chat/new | Text, confirmations, new conversation |
| POST /api/voice/listen, /voice/stop; GET /voice/devices | Voice control |
| GET, PUT /api/activation/settings | Clap settings |
| POST /api/activation/heartbeat, /test, /trigger | Agent communication |
| GET /api/automation; POST /automation/run | Allow-list, log, run |
| GET, POST /api/notes; PUT, DELETE /notes/{id} | Notes |
| GET, POST /api/tasks; PUT, DELETE /tasks/{id} | Tasks |
| GET, DELETE /api/history; GET, DELETE /history/{id} | History |
| GET /api/system/status | Monitoring and provider health |
| GET /api/system/processes | Closable apps by memory |
| GET, PUT /api/settings | Preferences |

Deletions require `?confirm=true`.

## Frontend
`context` holds live state from the WebSocket, `services` does HTTP and WebSocket, `pages` has one file per sidebar item,
`components` has Hologram, Chat, Sidebar, StatusIndicator and ClapSettings.

## Hardware limits (i5/i7 U-series, UHD 620, 16 GB)
- Local models run on the CPU. Expect seconds, not instant replies; start with a 1.5B model and measure with `scripts/benchmark_ollama.py`.
- Whisper `base.en` int8 is the default; use `tiny.en` if recognition is slow.
- The hologram is a 2D canvas capped at 30 fps and paused when hidden.

## Future Android
Business logic is in the backend. Android would need real user authentication, HTTPS and network exposure; none is in this version.

## Roadmap
| Phase | Code | Verified on Windows hardware |
|---|---|---|
| 1 Foundation | written, tested | pending |
| 2 AI | written, tested with mocked providers | pending (real OpenAI and Ollama) |
| 3 Double clap, startup | written, detector tested with synthetic audio | pending |
| 4 Voice | written | pending |
| 5 Automation | written, validation tested | pending |
| 6 Notes, tasks, history | written, tested | pending |
| 7 Interface | written, checked in Chrome | pending |
| 8 Integration, performance | partial | pending |
| 9 Documentation | draft | add real results and screenshots |
