# A.E.G.I.S. voice integration (JARVIS-adapted)

This update adapts selected voice technologies from the supplied JARVIS source to A.E.G.I.S.'s existing FastAPI + React architecture. It does not copy the JARVIS PyQt application or replace A.E.G.I.S.'s Gemini/Qwen orchestration, SQLite history, chat streaming, or desktop automation.

## Included in this update

- **Edge TTS output:** streamed A.E.G.I.S. answer chunks are synthesized by the backend using `en-US-GuyNeural` and played by the browser. The browser can stop playback when the user interrupts. If Edge TTS is unavailable, the existing browser SpeechSynthesis engine is used as a fallback.
- **Whisper transcription API:** `POST /api/voice/transcribe` accepts a browser-recorded audio file and uses `faster-whisper` in CPU/int8 mode when installed. Whisper is lazy-loaded; it does not slow backend startup.
- **Voice status API:** `GET /api/voice/status` reports the selected TTS voice and whether faster-whisper is installed.
- **Configuration:** `.env` can override the voice and Whisper model without changing source code.

## Important current limitations

- The existing browser Web Speech API remains the active microphone-to-text path in this first integration. The Whisper endpoint is available for the next microphone-capture integration step, but the current React microphone button does not yet upload recordings to it.
- JARVIS's OpenWakeWord wake-word detector is not enabled in this update. It needs a continuously running microphone capture loop and explicit user opt-in.
- JARVIS's `EchoGuard` and native `sounddevice` device-selection modules were not copied wholesale. A browser-managed microphone and server-generated MP3 playback use a different audio lifecycle. The current A.E.G.I.S. interruption meter remains in place; acoustic echo cancellation still needs testing on the target laptop.
- Edge TTS requires internet access. The default voice is a male English voice. Voice availability can vary by provider/region.
- Whisper is optional and needs a one-time model download. On this laptop, `base` with CPU/int8 is the recommended starting point. It may still be slower than browser speech recognition.

## Install on Windows

Open PowerShell in the A.E.G.I.S. project root, activate the existing virtual environment, and install the updated backend requirements:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r .\backend\requirements.txt
```

Restart the backend after installation:

```powershell
.\start-backend.ps1
```

Check the voice service:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/voice/status
```

Expected status includes `tts: edge-tts` and `tts_voice: en-US-GuyNeural`. Test synthesis from PowerShell:

```powershell
$body = @{ text = "Hello. A.E.G.I.S. voice engine is online." } | ConvertTo-Json
Invoke-WebRequest -Uri http://127.0.0.1:8000/api/voice/speak -Method Post -ContentType "application/json" -Body $body -OutFile "$env:TEMP\aegis-voice-test.mp3"
Start-Process "$env:TEMP\aegis-voice-test.mp3"
```

## Optional: install offline Whisper

Whisper is intentionally optional because it downloads additional packages and a speech model. Install it only when you are ready to test the transcription endpoint:

```powershell
python -m pip install "faster-whisper>=1.1,<2"
```

Default settings:

```dotenv
AEGIS_TTS_VOICE=en-US-GuyNeural
AEGIS_STT_MODEL=base
AEGIS_STT_LANGUAGE=en
AEGIS_STT_MAX_UPLOAD_MB=15
```

Put these in the repository-root `.env` file if you want to override defaults. Do not upload `.env` or API keys to GitHub.

## API examples

- `GET /api/voice/status`
- `POST /api/voice/speak` with JSON body `{"text":"Hello from A.E.G.I.S."}`; returns `audio/mpeg`.
- `POST /api/voice/transcribe` with multipart form field `file`; returns `{"text":"...","engine":"faster-whisper","model":"base"}`.

The transcription endpoint accepts common browser audio formats such as WebM, WAV, MP3, M4A, OGG and MP4. The audio upload limit defaults to 15 MB.

## Next integration milestone

Connect React microphone capture (MediaRecorder) to `/api/voice/transcribe`, then add OpenWakeWord as an opt-in local wake-word service. Test echo and barge-in on the actual HP laptop before enabling automatic full-duplex listening by default.
