# Gemini API Setup

1. Open [Google AI Studio API keys](https://aistudio.google.com/api-keys).
2. Create or select a project and create an API key.
3. In the project root, copy `.env.example` to `.env` if you have not already done so.
4. Set `GEMINI_API_KEY=...` in `.env`.
5. Keep the key private. Do not put it in `frontend/.env`, `App.tsx`, screenshots, GitHub, or chat messages.
6. Restart the FastAPI backend so it reloads the environment.
7. Call `GET http://127.0.0.1:8000/api/system/status` and confirm `gemini.configured` is `true`.
8. Select Online or Hybrid mode and send a short prompt.

The default text model is `gemini-3.8-flash`. You can change `GEMINI_MODEL` in `.env` if your AI Studio project has access to another supported model.

## Cost and data notes

Gemini API has account-, model-, project-, and region-dependent quotas and pricing. Check the current [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing) and your AI Studio usage dashboard before extended use. Free-tier and paid-tier data handling differs; do not send secrets or sensitive personal data. A.E.G.I.S. sets `store=false` for Interactions API calls and keeps its own history in SQLite, but this does not mean Google does not process the content under the applicable API terms.
