# A.E.G.I.S.
**Artificial Intelligence for Enhanced Guidance and Intelligent Support**: a hybrid AI assistant for Windows 10/11.
Clap twice, speak, and it answers.

## Install
Needs [Python 3.11 or 3.12](https://www.python.org), [Node.js LTS](https://nodejs.org), Microsoft Edge or Chrome, and optionally [Ollama](https://ollama.com).

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
ollama pull qwen2.5:1.5b          # optional local model
notepad backend\.env              # add OPENAI_API_KEY
```
Then double-click the **AEGIS** desktop shortcut. In Windows: Settings > Privacy & security > Microphone, allow desktop apps.

The OpenAI API is billed separately from a ChatGPT subscription. Without a key, Hybrid mode answers with Ollama.
`backend/.env.example` shows how to use another OpenAI-compatible service such as Gemini.

To stop the background service: `backend\.venv\Scripts\python.exe backend\run_agent.pyw --quit`

## Documents
- [User guide](docs/USER_GUIDE.md)
- [Architecture, database, API, diagrams, roadmap](docs/ARCHITECTURE.md)
- [Test cases and results](docs/TESTING.md)

## Develop
```powershell
cd backend;  .\.venv\Scripts\python.exe -m pytest
cd frontend; npm test; npm run dev    # needs VITE_AEGIS_TOKEN in frontend\.env.local (value of backend\data\api_token)
```
