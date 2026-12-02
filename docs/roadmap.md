# A.E.G.I.S. Development Roadmap

## Completed in the current desktop MVP
- [x] React + TypeScript dashboard with live voice activity visualizer.
- [x] FastAPI backend and CORS configuration.
- [x] Local AI through Ollama / Qwen.
- [x] Gemini text provider using the Interactions API.
- [x] Hybrid routing (Gemini first, Ollama fallback).
- [x] SQLite conversation history, retrieval, restore and deletion.
- [x] Browser speech input and spoken output.
- [x] Hands-free listen-again behaviour while the browser page remains open.
- [x] Allow-listed desktop application and website actions.

## Next development phases

### Phase 1 — Stabilise and test provider integration
- [ ] Add a Gemini API key in local `.env` and test an online prompt.
- [ ] Test Hybrid fallback with internet disabled or a missing Gemini key.
- [ ] Add automated backend tests and structured request logging.
- [ ] Add streamed text responses to the React UI.

### Phase 2 — Real-time voice
- [ ] Integrate Gemini Live API with streaming audio.
- [ ] Add interruption / barge-in and turn detection.
- [ ] Evaluate Sinhala and English voice interaction on the target laptop.
- [ ] Add a proper local wake-word service for Windows.

### Phase 3 — Intelligent memory
- [ ] Add user-approved personal facts separate from conversation history.
- [ ] Add memory review, edit and forget controls.
- [ ] Add data export and retention settings.

### Phase 4 — Safe automation
- [ ] Add typed tool declarations and intent routing.
- [ ] Require user confirmation for actions that change files or system state.
- [ ] Add audit logs, cancellation and allow-list settings.

### Phase 5 — Android companion
- [ ] Create Kotlin / Jetpack Compose application.
- [ ] Add secure pairing/authentication with the backend.
- [ ] Add chat, history and streaming voice UI.
- [ ] Test Android-to-laptop connectivity.

### Phase 6 — Vision and integrations
- [ ] Add user-approved screen capture and image understanding.
- [ ] Add document upload and summarisation.
- [ ] Add optional web search, calendar and email integrations.

## Acceptance target for the current MVP
1. Local mode returns a Qwen response when Ollama is running.
2. Online mode returns a Gemini response when `GEMINI_API_KEY` is valid.
3. Hybrid mode uses Gemini first and Qwen as fallback.
4. All chat turns are stored and retrievable in SQLite.
5. API credentials are not present in the frontend or Git history.
6. Automation cannot run arbitrary commands.
