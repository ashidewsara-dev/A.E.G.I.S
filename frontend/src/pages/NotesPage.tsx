import { FormEvent, useState } from 'react';
import { useAssistant } from '../context/AssistantContext';
import { useData } from '../hooks/useData';
import { api } from '../services/api';
import type { Note } from '../types';

const EMPTY = { note_id: 0, title: '', content: '', category: 'general' };

export default function NotesPage() {
  const [q, setQ] = useState('');
  const { data, error, loading, reload } = useData<Note[]>(`/notes?q=${encodeURIComponent(q)}`);
  const { fail } = useAssistant();
  const [form, setForm] = useState(EMPTY);

  const save = (e: FormEvent) => {
    e.preventDefault();
    const { note_id, title, content, category } = form;
    api(note_id ? `/notes/${note_id}` : '/notes', note_id ? 'PUT' : 'POST', { title, content, category: category || 'general' })
      .then(() => { setForm(EMPTY); reload(); }).catch(fail);
  };
  const remove = (n: Note) => {
    if (window.confirm(`Delete the note “${n.title}”?`)) api(`/notes/${n.note_id}?confirm=true`, 'DELETE').then(() => { setForm(EMPTY); reload(); }).catch(fail);
  };

  return (
    <div className="page">
      <h2>Notes</h2>
      <form className="panel stack" onSubmit={save}>
        <input required maxLength={200} placeholder="Title" aria-label="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        <textarea required rows={3} placeholder="Note" aria-label="Note" value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} />
        <div className="row">
          <input maxLength={60} placeholder="Category" aria-label="Category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
          <button className="primary">{form.note_id ? 'Save changes' : 'Add note'}</button>
          {form.note_id > 0 && <button type="button" onClick={() => setForm(EMPTY)}>Cancel</button>}
        </div>
      </form>
      <input placeholder="Search notes" aria-label="Search notes" value={q} onChange={(e) => setQ(e.target.value)} />
      {error && <p className="warn">{error}</p>}
      {loading && <p>Loading…</p>}
      {data && !data.length && <p className="hint">No notes found.</p>}
      {data?.map((n) => (
        <article key={n.note_id} className="panel">
          <div className="row spread"><h3>{n.title}</h3><div className="row"><button onClick={() => setForm(n)}>Edit</button><button onClick={() => remove(n)}>Delete</button></div></div>
          <p>{n.content}</p>
          <small>{n.category} · created {new Date(n.created_at).toLocaleString()} · updated {new Date(n.updated_at).toLocaleString()}</small>
        </article>
      ))}
    </div>
  );
}
