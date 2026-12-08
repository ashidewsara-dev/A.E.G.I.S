import { useCallback, useEffect, useState } from "react";
import { JSON_HEADERS, apiFetch, type User } from "../api";

type Task = { id: string; title: string; due_at: string | null; status: "open" | "done" };
type Note = { id: string; title: string; content: string; updated_at: string };

const dueLabel = (due: string) =>
  new Date(due).toLocaleString([], { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

async function readJson(response: Response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "That did not work.");
  return data;
}

/** Tasks and notes. `refreshKey` changes after each chat message so voice-made items appear. */
export function TasksNotes({ refreshKey }: { refreshKey: number }) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [notes, setNotes] = useState<Note[]>([]);
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  const [noteText, setNoteText] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [taskData, noteData] = await Promise.all([
        apiFetch("/api/tasks").then(readJson),
        apiFetch("/api/notes").then(readJson),
      ]);
      setTasks(taskData.tasks ?? []);
      setNotes(noteData.notes ?? []);
      setError("");
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not load.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  const send = async <T,>(path: string, init: RequestInit, apply: (data: T) => void) => {
    try {
      apply(await readJson(await apiFetch(path, init)));
      setError("");
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "That did not work.");
    }
  };

  const setTaskList = (data: { tasks: Task[] }) => setTasks(data.tasks);
  const setNoteList = (data: { notes: Note[] }) => setNotes(data.notes);

  const open = tasks.filter((task) => task.status === "open");
  const done = tasks.filter((task) => task.status === "done");

  const taskRow = (task: Task) => (
    <li key={task.id} className={task.status === "done" ? "done" : ""}>
      <input
        type="checkbox"
        checked={task.status === "done"}
        aria-label={`Mark ${task.title} as ${task.status === "done" ? "open" : "done"}`}
        onChange={() =>
          void send(`/api/tasks/${task.id}`, { method: "PATCH", headers: JSON_HEADERS, body: JSON.stringify({ status: task.status === "done" ? "open" : "done" }) }, setTaskList)
        }
      />
      <div>
        <span>{task.title}</span>
        {task.due_at && <small>Due {dueLabel(task.due_at)}</small>}
      </div>
      <button
        type="button"
        aria-label={`Rename ${task.title}`}
        onClick={() => {
          const next = window.prompt("Task name", task.title);
          if (next && next.trim()) void send(`/api/tasks/${task.id}`, { method: "PATCH", headers: JSON_HEADERS, body: JSON.stringify({ title: next.trim() }) }, setTaskList);
        }}
      >
        ✎
      </button>
      <button
        type="button"
        aria-label={`Delete ${task.title}`}
        onClick={() => {
          if (window.confirm(`Delete the task "${task.title}"?`)) void send(`/api/tasks/${task.id}`, { method: "DELETE" }, setTaskList);
        }}
      >
        ×
      </button>
    </li>
  );

  return (
    <div className="split two">
      <div className="panel page">
        <h3>Tasks</h3>
        <p className="muted">Say “Add a task to buy milk tomorrow at 5 pm”, or add one here.</p>
        <form
          className="add"
          onSubmit={(event) => {
            event.preventDefault();
            if (!title.trim()) return;
            void send("/api/tasks", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ title, due_at: due || null }) }, setTaskList);
            setTitle("");
            setDue("");
          }}
        >
          <input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="New task" aria-label="Task title" maxLength={200} required />
          <input type="datetime-local" value={due} onChange={(event) => setDue(event.target.value)} aria-label="Due date and time (optional)" />
          <button type="submit">Add</button>
        </form>
        {error && <p className="auth-error" role="alert">{error}</p>}
        <ul className="checklist">
          {open.length === 0 && <li className="none">No open tasks.</li>}
          {open.map(taskRow)}
        </ul>
        {done.length > 0 && (
          <>
            <h4>Completed</h4>
            <ul className="checklist">{done.map(taskRow)}</ul>
          </>
        )}
      </div>

      <div className="panel page">
        <h3>Notes</h3>
        <p className="muted">Say “Take a note that the exam is on Friday”, or write one here.</p>
        <form
          className="add"
          onSubmit={(event) => {
            event.preventDefault();
            if (!noteText.trim()) return;
            void send("/api/notes", { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ content: noteText }) }, setNoteList);
            setNoteText("");
          }}
        >
          <input value={noteText} onChange={(event) => setNoteText(event.target.value)} placeholder="New note" aria-label="Note text" maxLength={5000} required />
          <button type="submit">Save</button>
        </form>
        <ul className="notes-list">
          {notes.length === 0 && <li className="none">No notes yet.</li>}
          {notes.map((note) => (
            <li key={note.id}>
              <div>
                <strong>{note.title}</strong>
                {note.content && note.content !== note.title && <p>{note.content}</p>}
                <small>{new Date(note.updated_at).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</small>
              </div>
              <button
                type="button"
                aria-label={`Delete note ${note.title}`}
                onClick={() => {
                  if (window.confirm("Delete this note?")) void send(`/api/notes/${note.id}`, { method: "DELETE" }, setNoteList);
                }}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

type Device = { id: string; device_type: string; name: string; last_seen: string };
type Action = { id: number; action_name: string; status: string; detail: string; created_at: string };
type RouteStats = {
  requests: number;
  failures: number;
  first_avg_ms?: number;
  total_avg_ms?: number;
  total_p50_ms?: number;
  total_p95_ms?: number;
};
type Evaluation = {
  latency: Record<string, RouteStats>;
  actions: { task_success_rate: number | null; rejected_unauthorized: number };
};
export type WakeInfo = { running: boolean; listening: boolean; phrase: string; error: string; enabled: boolean };

const ms = (value?: number) => (value === undefined ? "—" : `${Math.round(value)} ms`);

const ROUTE_NAMES: Record<string, string> = {
  direct: "Direct commands (no AI)",
  local: "Local AI (Qwen)",
  online: "Online AI (Claude)",
  fallback: "Local AI after Claude failed",
  other: "Other / errors",
};

/** Account, privacy controls, the action log and the evaluation figures. */
export function SecurityPanel({ user, onSignOut, onHistoryCleared }: { user: User; onSignOut: () => void; onHistoryCleared: () => void }) {
  const [devices, setDevices] = useState<Device[]>([]);
  const [saveHistory, setSaveHistory] = useState(true);
  const [actions, setActions] = useState<Action[]>([]);
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const [wake, setWake] = useState<WakeInfo | null>(null);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const me = await readJson(await apiFetch("/api/auth/me"));
      setDevices(me.devices ?? []);
      setSaveHistory(me.preferences?.save_history !== "false");
      setActions((await readJson(await apiFetch("/api/actions?limit=30"))).actions ?? []);
      setEvaluation(await readJson(await apiFetch("/api/metrics/evaluation")));
      setWake(await readJson(await apiFetch("/api/wake/status")));
    } catch (problem) {
      setMessage(problem instanceof Error ? problem.message : "Could not load.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const toggleHistory = async () => {
    const next = !saveHistory;
    try {
      await readJson(await apiFetch("/api/settings", { method: "PUT", headers: JSON_HEADERS, body: JSON.stringify({ key: "save_history", value: String(next) }) }));
      setSaveHistory(next);
      setMessage(next ? "Chats will be saved." : "New chats will not be saved.");
      void load();
    } catch (problem) {
      setMessage(problem instanceof Error ? problem.message : "Could not change the setting.");
    }
  };

  const clearHistory = async () => {
    if (!window.confirm("Delete ALL saved conversations? This cannot be undone.")) return;
    try {
      const data = await readJson(await apiFetch("/api/chat/conversations", { method: "DELETE" }));
      setMessage(`Deleted ${data.removed} conversation${data.removed === 1 ? "" : "s"}.`);
      onHistoryCleared();
      void load();
    } catch (problem) {
      setMessage(problem instanceof Error ? problem.message : "Could not delete.");
    }
  };

  return (
    <div className="stack">
      <div className="panel page">
        <h3>Account</h3>
        <p>{user.display_name || "Local user"}{user.email && <span className="muted"> · {user.email}</span>}</p>
        {devices.length > 0 && (
          <ul className="log">
            {devices.map((device) => (
              <li key={device.id}><span>{device.name || device.device_type}</span><small>{device.device_type} · last seen {new Date(device.last_seen).toLocaleString()}</small></li>
            ))}
          </ul>
        )}
        {user.email && <button type="button" className="wide" onClick={onSignOut}>Sign out</button>}
      </div>

      <div className="panel page">
        <h3>Privacy</h3>
        <p className="muted">
          Online and Hybrid mode send your message, the last few messages and your saved notes, tasks and events to Claude (Anthropic) so it can answer.
          Local mode and direct commands never leave this computer. Each answer is labelled in the chat.
        </p>
        <div className="button-row">
          <button type="button" className={saveHistory ? "on" : ""} onClick={() => void toggleHistory()}>Save chat history: {saveHistory ? "on" : "off"}</button>
          <button type="button" onClick={() => void clearHistory()}>Delete all chat history</button>
        </div>
        {message && <p className="muted" role="status">{message}</p>}
      </div>

      <div className="panel page">
        <h3>Wake word</h3>
        {wake ? (
          <p>
            <span className={`live ${wake.running && wake.listening ? "" : "off"}`}>{wake.running && wake.listening ? `Listening for “${wake.phrase}”` : "Not listening"}</span>
            {wake.error && <span className="auth-error"> {wake.error}</span>}
          </p>
        ) : <p className="muted">Unavailable.</p>}
        <p className="muted">The microphone is used by the wake word only while the Wake word switch is on, and the audio is processed on this computer.</p>
      </div>

      <div className="panel page">
        <div className="card-head"><h3>Measured performance</h3><button type="button" className="link" onClick={() => void load()}>Refresh</button></div>
        {evaluation && Object.keys(evaluation.latency).length > 0 ? (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Route</th><th>Requests</th><th>Failed</th><th>First words</th><th>Average</th><th>Median</th><th>95th %</th></tr></thead>
              <tbody>
                {(Object.entries(evaluation.latency) as [string, RouteStats][]).map(([route, stats]) => (
                  <tr key={route}>
                    <td>{ROUTE_NAMES[route] ?? route}</td><td>{stats.requests}</td><td>{stats.failures}</td>
                    <td>{ms(stats.first_avg_ms)}</td><td>{ms(stats.total_avg_ms)}</td><td>{ms(stats.total_p50_ms)}</td><td>{ms(stats.total_p95_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="muted">No requests measured yet. Use the assistant and come back.</p>}
        {evaluation && (
          <p className="muted">
            Action success rate: <b>{evaluation.actions.task_success_rate === null ? "—" : `${evaluation.actions.task_success_rate}%`}</b>
            {" · "}Rejected unauthorised requests: <b>{evaluation.actions.rejected_unauthorized}</b>
          </p>
        )}
      </div>

      <div className="panel page">
        <h3>Action log</h3>
        <ul className="log">
          {actions.length === 0 && <li className="none">Nothing recorded yet.</li>}
          {actions.map((action) => (
            <li key={action.id}>
              <span>{action.action_name.replace(/_/g, " ")} <b className={`status ${action.status}`}>{action.status.replace(/_/g, " ")}</b></span>
              <small>{new Date(action.created_at).toLocaleString()}{action.detail && ` · ${action.detail}`}</small>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
