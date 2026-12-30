import { useState } from 'react';
import { useAssistant } from '../context/AssistantContext';
import { useData } from '../hooks/useData';
import { api } from '../services/api';
import type { ChatMessage } from '../types';

interface Conversation { conversation_id: number; title: string; created_at: string }

export default function HistoryPage() {
  const [q, setQ] = useState('');
  const [open, setOpen] = useState<{ id: number; messages: ChatMessage[] }>();
  const { data, error, reload } = useData<Conversation[]>(`/history?q=${encodeURIComponent(q)}`);
  const { fail, settings } = useAssistant();
  const show = (id: number) => api<ChatMessage[]>(`/history/${id}`).then((messages) => setOpen({ id, messages })).catch(fail);
  const remove = (path: string, question: string) => {
    if (window.confirm(question)) api(path, 'DELETE').then(() => { setOpen(undefined); reload(); }).catch(fail);
  };
  return (
    <div className="page">
      <div className="row spread"><h2>History</h2><button onClick={() => remove('/history?confirm=true', 'Delete ALL stored conversations?')}>Delete all</button></div>
      {settings && !settings.history_enabled && <p className="hint">History storage is off. New messages are not saved.</p>}
      <input placeholder="Search history" aria-label="Search history" value={q} onChange={(e) => setQ(e.target.value)} />
      {error && <p className="warn">{error}</p>}
      {data && !data.length && <p className="hint">No saved conversations.</p>}
      {data?.map((c) => (
        <article key={c.conversation_id} className="panel">
          <div className="row spread">
            <button className="link" onClick={() => show(c.conversation_id)}>{c.title}</button>
            <div className="row"><small>{new Date(c.created_at).toLocaleString()}</small><button onClick={() => remove(`/history/${c.conversation_id}?confirm=true`, 'Delete this conversation?')}>Delete</button></div>
          </div>
          {open?.id === c.conversation_id && open.messages.map((m, i) => <div key={i} className={`message ${m.role}`}>{m.content}</div>)}
        </article>
      ))}
    </div>
  );
}
