# Testing

## Automated results (23 December 2026)
Environment: Linux cloud machine, 2 CPU cores, Python 3.13, no microphone or speakers. **Not** the target laptop.

- Backend: 56 of 56 pytest tests passed (intent, dates, fallback, database, API security, automation validation, clap logic).
- Frontend: 2 of 2 Vitest tests passed; TypeScript build succeeded.
- End to end: agent started the server, a second launch exited, the dashboard created a task and streamed a reply from a
  stand-in Ollama server, the missing microphone was reported without a crash, and `--quit` stopped both processes.

| Measurement (same machine) | Result |
|---|---|
| Idle agent, no audio stream | 0.3 % of one core, 59 MB RAM |
| Idle server, no speech model loaded | 0.3 % of one core, 100 MB RAM |
| Clap detector | 1.14 ms CPU per second of audio (quiet input) |
| Dashboard HTML response | 3.7 ms (not full page load) |

## Manual tests on the HP EliteBook (fill in)
| # | Test | Expected | Actual | Pass? |
|---|---|---|---|---|
| 1 | Turn on Start with Windows, restart | Agent runs, no window | | |
| 2 | One clap, 20 times | No activation | | |
| 3 | Double clap at 1 m, 20 times | Count of activations | | |
| 4 | 30 minutes of normal noise / music | Count of false activations | | |
| 5 | Double clap with window minimised | Restored and in front | | |
| 6 | Speak a question after clapping | Transcribed, answered aloud | | |
| 7 | Stop button while speaking | Speech stops | | |
| 8 | Disconnect internet in Hybrid mode | Ollama answers, labelled | | |
| 9 | Local mode | No OpenAI traffic | | |
| 10 | Open Chrome, folder, media keys, lock | Work; lock asks first | | |
| 11 | Deny microphone permission | Clear error, app keeps running | | |

| Measure on laptop | How | Result |
|---|---|---|
| Background CPU and RAM | Task Manager, after 10 minutes | |
| Clap to LISTENING latency | Phone video | |
| Speech to text time | Phone video | |
| OpenAI first word | Stopwatch | |
| Ollama first word and tokens/s | scripts/benchmark_ollama.py | |
| Dashboard load | Edge developer tools | |

## Phone connection
`backend/tests/test_mobile.py` (automated, run on Linux) covers: requests without pairing are refused, laptop-only
routes are not exposed, the pairing code is single use with limited guesses, public IP addresses are refused,
phone commands and confirmations use the same data as the laptop, edit conflicts are refused, and phone changes
refresh the dashboard.

Still to test by hand (record the real result): app build, pairing, typed command, voice command, spoken reply,
notes and tasks sync both ways, system meters, Optimize RAM, closing an app, disconnect.
