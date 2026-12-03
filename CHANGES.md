# Speed and voice update

## Install
1. Revoke the old Gemini key in Google AI Studio and create a new one. The old `.env` is in this project's Git history.
2. Extract this folder somewhere new. Copy `.env.example` to `.env` and paste the new key.
   If you reuse your old `.env`, set `GEMINI_MODEL=gemini-3.5-flash-lite` and remove any `GEMINI_THINKING_LEVEL` line.
3. To keep old chats, copy `backend/data/aegis_memory.db` from your old folder.
4. Run `.\setup.ps1`, then `.\start-backend.ps1` and `.\start-frontend.ps1` (two windows). Use Chrome or Edge.

## Measure the delay
    cd backend
    ..\.venv\Scripts\python.exe diagnose.py
The backend window also prints `[timing]` lines for every answer.

## What changed
- Speech starts from the first phrase, and the text appears when the voice starts (1.5 s maximum wait).
- Your question is sent 0.5 to 0.8 s after you stop talking.
- Hybrid mode leaves Gemini after 6 s of silence and uses Qwen; it retries Gemini after 60 s.
- Qwen is loaded at startup, stays loaded for 30 minutes, and gets shorter history and answers.
- Default Gemini model is `gemini-3.5-flash-lite`.
- Fixed: hands-free mode could use an old conversation ID or AI mode.
- Escape or the microphone button stops the current answer.

## Settings to tune
- Cuts you off mid-sentence: raise `SILENCE_MS` in `frontend/src/App.tsx`.
- Interrupts itself through speakers: raise `BARGE_IN_LEVEL`, or use headphones.
- Qwen still slow: run `ollama pull qwen2.5:1.5b` and set `OLLAMA_MODEL=qwen2.5:1.5b` (faster, less accurate).
