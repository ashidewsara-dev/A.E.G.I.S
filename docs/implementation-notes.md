# Implementation Notes — Gemini Edition

This package rebuilds the uploaded desktop source tree, excludes the copied `.venv-1` directory, removes the empty local `.env` file from the distribution, and adds a clean `.env.example`.

## Changes in this edition

- Implements the formerly empty `backend/app/services/online_ai.py` using Google's Gemini Interactions API over HTTPX.
- Adds centralized environment configuration in `backend/app/core/config.py`.
- Changes provider orchestration to support Local, Online, and Hybrid modes.
- Makes Hybrid try Gemini first and fall back to Ollama/Qwen.
- Keeps SQLite conversation history local and sends recent context as typed Interactions API steps with `store=false`.
- Adds `GET /api/system/status` to check whether a Gemini key is configured and whether Ollama is reachable.
- Optimizes the local Ollama request with a warm-model setting and bounded context/output.
- Adds setup and start scripts for Windows PowerShell.
- Updates the README, requirements, architecture, setup and roadmap documentation.
- Adds unit tests for Gemini payload conversion, response extraction and provider routing.

## Not included as completed features

The package does not yet implement Gemini Live streaming audio, a permanent wake-word daemon, Android, long-term personal facts, LLM-driven tool/function calling, cloud web search grounding, screen capture, or automatic computer-control planning. Those are separate implementation and testing milestones.
