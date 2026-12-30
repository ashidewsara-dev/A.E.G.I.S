import { FormEvent, useState } from 'react';
import { useAssistant } from '../context/AssistantContext';
import { useData } from '../hooks/useData';
import { api } from '../services/api';
import type { Task } from '../types';

const EMPTY = { task_id: 0, title: '', due_at: '', priority: 'normal' as Task['priority'], status: 'pending' as Task['status'] };

export default function TasksPage() {
  const [view, setView] = useState('pending');
  const [q, setQ] = useState('');
  const { data, error, loading, reload } = useData<Task[]>(`/tasks?view=${view}&q=${encodeURIComponent(q)}`);
  const { fail } = useAssistant();
  const [form, setForm] = useState(EMPTY);

  const put = (t: typeof EMPTY) => {
    const body = { title: t.title, due_at: t.due_at || null, priority: t.priority, status: t.status };
    return api(t.task_id ? `/tasks/${t.task_id}` : '/tasks', t.task_id ? 'PUT' : 'POST', body).then(() => { setForm(EMPTY); reload(); }).catch(fail);
  };
  const save = (e: FormEvent) => { e.preventDefault(); put(form); };
  const remove = (t: Task) => {
    if (window.confirm(`Delete the task “${t.title}”?`)) api(`/tasks/${t.task_id}?confirm=true`, 'DELETE').then(reload).catch(fail);
  };
  const overdue = (t: Task) => t.status === 'pending' && !!t.due_at && new Date(t.due_at) < new Date();

  return (
    <div className="page">
      <h2>Tasks</h2>
      <form className="panel row wrap" onSubmit={save}>
        <input className="grow" required maxLength={300} placeholder="Task" aria-label="Task" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        <input type="datetime-local" aria-label="Due date" value={form.due_at.slice(0, 16)} onChange={(e) => setForm({ ...form, due_at: e.target.value })} />
        <select aria-label="Priority" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value as Task['priority'] })}>
          <option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option>
        </select>
        <button className="primary">{form.task_id ? 'Save' : 'Add task'}</button>
        {form.task_id > 0 && <button type="button" onClick={() => setForm(EMPTY)}>Cancel</button>}
      </form>
      <div className="row wrap">
        {['pending', 'overdue', 'completed', 'all'].map((v) => <button key={v} className={view === v ? 'primary' : ''} onClick={() => setView(v)}>{v}</button>)}
        <input className="grow" placeholder="Search tasks" aria-label="Search tasks" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {error && <p className="warn">{error}</p>}
      {loading && <p>Loading…</p>}
      {data && !data.length && <p className="hint">No tasks here.</p>}
      <ul className="plain">
        {data?.map((t) => (
          <li key={t.task_id} className="panel">
            <label className="check grow">
              <input type="checkbox" checked={t.status === 'completed'} onChange={() => put({ ...t, due_at: t.due_at ?? '', status: t.status === 'completed' ? 'pending' : 'completed' })} />
              <span className={t.status === 'completed' ? 'done' : ''}>{t.title}</span>
            </label>
            <small className={overdue(t) ? 'warn' : ''}>{t.priority}{t.due_at ? ` · ${overdue(t) ? 'overdue ' : ''}${new Date(t.due_at).toLocaleString()}` : ''}</small>
            <button onClick={() => setForm({ ...t, due_at: t.due_at ?? '' })}>Edit</button>
            <button onClick={() => remove(t)}>Delete</button>
          </li>
        ))}
      </ul>
    </div>
  );
}
