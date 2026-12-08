# A.E.G.I.S. — Software Requirements Specification

**Project:** Artificially Enhanced Guidance and Intelligent Support
**Version:** 2.0
**Status:** Desktop version implemented; the Android app is planned.

## 1. Project overview

A.E.G.I.S. is a modular AI personal assistant intended to operate on a Windows laptop first, with an Android companion planned. It combines a cloud language model with a local language model, persistent conversation history, voice interaction, and controlled desktop automation.

## 2. Functional requirements

| ID | Requirement | MVP status |
|---|---|---|
| FR-01 | The system shall accept text prompts. | Implemented |
| FR-02 | The system shall support an online Claude provider. | Implemented; requires user API key |
| FR-03 | The system shall support a local Ollama model. | Implemented; requires Ollama/model installed |
| FR-04 | The system shall provide Local, Online and Hybrid modes. | Implemented |
| FR-05 | Hybrid mode shall use Claude first and fall back to local Qwen. | Implemented |
| FR-06 | The system shall save, list, retrieve and delete conversations. | Implemented with SQLite |
| FR-07 | The system shall accept voice input and provide spoken responses. | Browser-based MVP implemented |
| FR-08 | The system shall provide hands-free listen-again behaviour while the browser page is open. | Browser-based MVP implemented |
| FR-09 | The system shall provide a background wake-word service. | Implemented (offline openWakeWord, runs with the backend) |
| FR-10 | The system shall launch selected approved laptop applications. | Implemented allow-list API |
| FR-11 | The system shall open validated HTTP/HTTPS websites. | Implemented |
| FR-12 | The system shall execute arbitrary AI-generated shell commands. | Prohibited by design |
| FR-13 | The system shall require explicit confirmation before sensitive/destructive actions. | Implemented (yes/no prompt, action log) |
| FR-14 | The system shall provide an Android companion. | Planned |
| FR-15 | The system shall provide real-time audio conversations through Claude Live. | Planned |
| FR-16 | The system shall provide user-controlled personal-fact memory. | Implemented; plus tasks, notes, accounts, sync API |

## 3. Non-functional requirements

- **Performance:** Provide responsive feedback and use cloud inference for the main conversation path where configured.
- **Usability:** Provide a friendly dashboard with visible listening, thinking, speaking and error states.
- **Security:** Keep API credentials on the backend; never execute arbitrary model-generated commands.
- **Reliability:** Provide readable provider errors and a local fallback in Hybrid mode.
- **Privacy:** Save conversation history locally. The app sends the recent context needed for a Claude response; it uses Interactions API `store=false`, but Google still processes submitted prompts under the user's applicable API tier and terms.
- **Maintainability:** Separate API routes, AI providers, orchestration, memory and automation into modules.
- **Cost efficiency:** Use configurable cloud models and keep a local fallback.

## 4. Technology stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12+, FastAPI, HTTPX |
| Frontend | React, TypeScript, Vite |
| Online AI | Claude Interactions API |
| Local AI | Ollama + Qwen 2.5 3B |
| Database | SQLite |
| Browser voice MVP | Web Speech API / SpeechSynthesis |
| Desktop automation | Python allow-list actions |
| Android (planned) | Kotlin, Jetpack Compose |

## 5. Initial acceptance criteria

1. The web app can send a prompt to the FastAPI backend.
2. Online mode uses Claude when a valid API key and model access are configured.
3. Local mode uses Ollama when the local service and model are installed.
4. Hybrid mode tries Claude first and falls back to Ollama on provider failure.
5. Conversation turns persist in SQLite and can be restored from the dashboard.
6. The browser can accept microphone input and speak text responses on supported browsers.
7. Automation is restricted to explicit approved actions.
8. Secrets are excluded from the source package and Git.

## 6. Constraints

- Claude usage is subject to model availability, region, quota, pricing and Google AI Studio terms.
- Browser speech recognition accuracy and language support vary by browser and platform.
- Local Qwen response speed is limited by the laptop's CPU/RAM and model size.
- The Android app and true background wake-word listener are not in this desktop MVP.
