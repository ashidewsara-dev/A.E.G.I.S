# Version 6 (app 2.0): wake word, Claude, full proposal features

## Update
1. Revoke the leaked Gemini key in Google AI Studio.
2. Replace `backend/app`, `frontend/src`, `.env.example`, `setup.ps1`, `README.md`; add `backend/requirements-wake.txt`, `backend/tests`, `backend/eval_latency.py`, `backend/diagnose.py`.
3. In `.env` add `ANTHROPIC_API_KEY=...` (paid credits needed). Gemini lines are no longer used.
4. Run `.\setup.ps1` again (installs the wake-word packages), restart both windows, create your account at the first screen. Old chats are kept and assigned to the first account.

## New
- Offline "Hey Jarvis" wake word in the backend; fallback to the old name-spotting mode.
- Claude replaces Gemini (streaming, web search with sources, Qwen fallback).
- Accounts and login, devices, tasks, notes, confirmations, action log, privacy controls, sync API, tests, latency measurements.
- Not included: Android app.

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

# Version 2: dashboard and new features

## Updating your working folder
Copy `backend/app`, `frontend/src`, `frontend/public` and `frontend/index.html` over your working folder.
Keep your own `.env` and `backend/data`. No new packages and no new `.env` lines are needed.
Restart both windows.

## New
- Wake word: turn on WAKE WORD, then say "Aegis, what time is it". Follow-ups need no name for 8 seconds.
  The browser listens continuously while this is on, and its speech service may process that audio online.
- Memory: "Remember that ...", "What do you remember about me", "Forget ...". Notes are also editable in the sidebar.
  Saved notes are sent to the AI model with your questions, including Gemini in Online or Hybrid mode.
- PC control: time, date, volume up/down, mute, play/pause music, next/previous song, lock my computer,
  open Downloads/Documents/Pictures/Music/Videos/Desktop, settings / Wi-Fi / Bluetooth / sound / display settings,
  snipping tool and more websites. No confirmation is asked before locking.
- Web search: used when a question contains words like latest, news, today's, weather, price or "search the web".
  Needs Gemini; your key's plan decides whether search is available.
- Hologram face (`frontend/public/face.png`) and logo (`frontend/public/logo.svg`).

## If the wake word is not heard
Add the spelling shown in the transcript to `frontend/src/voice/wake.ts`.

# Version 3: holographic dashboard

Replace the whole of `backend/app`, `frontend/src` and `frontend/public`, and `frontend/index.html`.
Keep your `.env` and `backend/data`. No new packages. Restart both windows, then press Ctrl+F5.

- New layout with side menu pages, your hologram artwork (`frontend/public/hologram.png`) and a new logo.
- CPU, RAM and storage (system drive) are live readings from the computer running the backend.
- Search finds saved chats and memory notes; press Enter to ask A.E.G.I.S. instead.
- The bell and Recent Activity list events since the page was opened.
- The hologram floats and glows while listening or speaking; its lips do not move.

# Version 4: control centre with live hologram

Replace the whole of `backend/app`, `frontend/src` and `frontend/public`, and `frontend/index.html`.
Keep your `.env` and `backend/data`. No new packages. Restart both windows, then press Ctrl+F5.

- Layout follows your second design. Upcoming Events sits where AI Intelligence was; AI Intelligence moved to the bottom.
- The hologram reacts to the microphone and the spoken answer; its mouth moves while speaking.
  The speaking motion is simulated (browsers do not expose the voice's loudness), so it is not exact lip-sync.
- Events: add them under Calendar & Reminders. Reminders are read aloud only while the page is open.
- Weather is for Colombo from Open-Meteo (change `CITY` in `frontend/src/App.tsx`). Battery needs Chrome or Edge.
- The speaker icon turns A.E.G.I.S.'s voice off and on. "Open VS Code" now works.
- To use another hologram picture, update `MOUTH` in `frontend/src/components/Hologram.tsx`.

# Version 5: calendar and reminders by voice

Replace `backend/app` and `frontend/src`, then restart both windows.

- "Remind me to call Amma at 5 pm" / "Remind me in 10 minutes to drink water"
- "Add event project presentation on December 10 at 10 am"
- "What are my reminders?" / "What are my events tomorrow?"
- "Cancel the dance practice reminder"
- If the time is missing, A.E.G.I.S. asks for it.
- Reminders are read aloud only while the page is open. Repeating reminders are not supported.
- Also fixed: reminders were not announced while hands-free or wake word mode was listening.
