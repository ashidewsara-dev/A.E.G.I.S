# User guide

## Activating
- **Double clap** (two crisp claps about a third of a second apart). The dashboard opens and listens.
- Or press the microphone button, or type.
- Claps are ignored while A.E.G.I.S. is already listening, thinking or speaking.
- Press the square button to interrupt. Then give the next instruction.

## Commands handled directly (no AI, works offline)
| Say | Result |
|---|---|
| What's the time? / What's the date? | Time or date |
| Show my system memory usage | RAM (also CPU, disk, battery) |
| Remember that … / Save a note about … | New note |
| Show my recent notes / Find my project notes | List or search |
| Delete this note | Asks to confirm |
| Add a task to … tomorrow at 5pm | New task (also "in 2 hours", "on Friday") |
| Show my pending tasks / What's overdue? | Task lists |
| Mark my assignment as completed | Completes the matching task |
| Open Chrome / Open YouTube / Open GitHub | Approved apps and sites |
| Search Google for … | Browser search |
| Search for images of … | Google Images in Edge |
| Open WhatsApp | WhatsApp desktop app |
| Send a message to NAME saying … | Asks to confirm, then sends |
| Open my A.E.G.I.S. project folder | Configured folder |
| Pause / next / volume up / mute | Media keys |
| Lock my computer | Asks to confirm |
| What's using my memory? / Show running tasks | Heaviest apps |
| Optimize my RAM | Unloads the local AI model, then asks before closing large apps |
| Close Spotify / Force close Spotify | Asks to confirm; force close loses unsaved work |

Anything else goes to the AI. The dashboard shows whether it went to OpenAI (online) or Ollama (local).
Answer a confirmation with the buttons or by saying "confirm" or "cancel" after pressing the microphone. It expires after 60 seconds.

## WhatsApp contacts
Create `backend/data/contacts.json`, numbers with country code: `{"kasun": "94771234567"}`.
A.E.G.I.S. presses Enter only when WhatsApp is the front window, and cannot verify delivery.

## Free-form commands
Other wordings are sent to OpenAI to pick the matching approved action (not in Local mode), so that text,
including message text, leaves the laptop. Numbers in contacts.json are not sent.

## Your own folders
Create `backend/data/folders.json`: `{"university": "C:/Users/you/Documents/NIBM"}` then say "open my university folder".

## Tuning the clap
Settings > Double-clap > **Test clap detection**.
- Claps missed: raise sensitivity, or turn noise filtering off.
- False activations: lower sensitivity and keep noise filtering on.

## Privacy
- Clap audio and command audio stay in memory on the laptop and are never saved.
- Speech is recognised locally. Only the text of AI questions (with recent conversation) is sent to OpenAI, and never in Local mode.
- History can be turned off or deleted. Notes and tasks are stored unencrypted in `backend/data/aegis.db`.
- There is no login. Anyone using your Windows account can use the assistant.

## Troubleshooting
Logs: `backend/data/agent.log` and `server.log`. A red "Clap mic" chip shows the reason when you hover over it.
