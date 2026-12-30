import { useState } from 'react';
import { useAssistant } from '../context/AssistantContext';
import { useData } from '../hooks/useData';
import { api } from '../services/api';

interface Catalogue { apps: string[]; sites: string[]; folders: string[]; log: { log_id: number; action_name: string; status: string; created_at: string }[] }
interface Result { text: string; confirmation_id?: string }

export default function AutomationPage() {
  const { data, error, reload } = useData<Catalogue>('/automation');
  const { fail } = useAssistant();
  const [result, setResult] = useState<Result>();
  const act = (p: Promise<Result>) => p.then((r) => { setResult(r); reload(); }).catch(fail);
  const run = (action: string, value = '') => act(api<Result>('/automation/run', 'POST', { action, value }));
  const answer = (approve: boolean) => act(api<Result>('/chat/confirm', 'POST', { confirmation_id: result!.confirmation_id, approve }));
  const group = (title: string, action: string, items: string[]) => (
    <section className="panel"><h3>{title}</h3><div className="wrap">{items.map((i) => <button key={i} onClick={() => run(action, i)}>{i}</button>)}</div></section>
  );
  return (
    <div className="page">
      <h2>Automation</h2>
      <p className="hint">Only the actions listed here can run. Add your own folders in backend/data/folders.json.</p>
      {error && <p className="warn">{error}</p>}
      {result && (
        <div className="panel row" role="status">{result.text}
          {result.confirmation_id && <><button className="primary" onClick={() => answer(true)}>Confirm</button><button onClick={() => answer(false)}>Cancel</button></>}
        </div>
      )}
      {data && <>
        {group('Applications', 'open_app', data.apps)}
        {group('Websites', 'open_site', data.sites)}
        {group('Folders', 'open_folder', data.folders)}
        <section className="panel"><h3>System</h3><div className="wrap"><button onClick={() => run('media', 'play')}>Play / pause</button><button onClick={() => run('media', 'mute')}>Mute</button><button onClick={() => run('lock')}>Lock computer</button></div></section>
        <section className="panel"><h3>Action log</h3>
          {!data.log.length && <p className="hint">Nothing has run yet.</p>}
          <ul className="plain">{data.log.slice(0, 10).map((l) => <li key={l.log_id}><span>{l.action_name}</span><small>{l.status} · {new Date(l.created_at).toLocaleString()}</small></li>)}</ul>
        </section>
      </>}
    </div>
  );
}
