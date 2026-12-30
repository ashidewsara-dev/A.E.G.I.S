import { useEffect, useRef, useState } from 'react';
import { useAssistant } from '../context/AssistantContext';
import { api } from '../services/api';

interface Running { name: string; memory_mb: number; processes: number }

export default function SystemPanel() {
  const { status, send, revision, state } = useAssistant();
  const [apps, setApps] = useState<Running[]>([]);
  const history = useRef<{ cpu: number; ram: number }[]>([]);

  useEffect(() => {
    const load = () => { if (!document.hidden) api<Running[]>('/system/processes').then(setApps).catch(() => setApps([])); };
    load();
    const timer = window.setInterval(load, 8000);
    return () => window.clearInterval(timer);
  }, [revision, state]);

  useEffect(() => {
    if (status) history.current = [...history.current, { cpu: status.cpu_percent, ram: status.ram_percent }].slice(-40);
  }, [status]);

  if (!status) return <p className="hint">Waiting for system data…</p>;
  const line = (key: 'cpu' | 'ram') => history.current.map((p, i) => `${(i / 39) * 200},${40 - p[key] * 0.4}`).join(' ');
  const meter = (label: string, percent: number, detail: string) => (
    <div className="meter">
      <div className="row spread"><span>{label}</span><b>{Math.round(percent)}%</b></div>
      <div className="bar" role="meter" aria-label={label} aria-valuenow={Math.round(percent)} aria-valuemin={0} aria-valuemax={100}>
        <i className={percent >= 85 ? 'high' : ''} style={{ width: `${Math.min(100, percent)}%` }} />
      </div>
      <small>{detail}</small>
    </div>
  );

  return (
    <section className="system panel" aria-label="System usage">
      <div className="meters">
        {meter('CPU', status.cpu_percent, 'processor load')}
        {meter('RAM', status.ram_percent, `${status.ram_used_gb} of ${status.ram_total_gb} GB`)}
        {meter('Storage', status.disk_percent, `${status.disk_used_gb} used · ${status.disk_free_gb} GB free`)}
      </div>
      <svg viewBox="0 0 200 40" preserveAspectRatio="none" role="img" aria-label="Recent CPU and RAM usage">
        <polyline points={line('cpu')} className="cpu" />
        <polyline points={line('ram')} className="ram" />
      </svg>
      <div className="row spread">
        <small><span className="key cpu" /> CPU <span className="key ram" /> RAM</small>
        <button onClick={() => send('optimize my ram')}>Optimize RAM</button>
      </div>
      <ul className="plain apps">
        {apps.slice(0, 4).map((a) => (
          <li key={a.name}><span className="grow">{a.name}</span><small>{a.memory_mb} MB</small>
            <button onClick={() => send(`close ${a.name}`)} aria-label={`Close ${a.name}`}>Close</button></li>
        ))}
      </ul>
    </section>
  );
}
