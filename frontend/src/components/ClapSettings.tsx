import { useEffect, useState } from 'react';
import { useAssistant } from '../context/AssistantContext';
import { api } from '../services/api';
import type { Clap } from '../types';

export default function ClapSettings({ microphones }: { microphones: string[] }) {
  const { clapHeard, fail, settings, saveSettings, status } = useAssistant();
  const [clap, setClap] = useState<Clap>();
  const [test, setTest] = useState<{ at: number; done: boolean }>();
  useEffect(() => { api<Clap>('/activation/settings').then(setClap).catch(fail); }, [fail]);
  useEffect(() => {
    if (!test || test.done) return;
    const timer = window.setTimeout(() => setTest({ ...test, done: true }), 15000);
    return () => window.clearTimeout(timer);
  }, [test]);
  if (!clap) return <p>Loading…</p>;

  const change = (patch: Partial<Clap>) => {
    const next = { ...clap, ...patch };
    setClap(next);
    api<Clap>('/activation/settings', 'PUT', next).catch(fail);
  };
  const heard = test && clapHeard > test.at;
  const range = (label: string, key: 'sensitivity' | 'minimum_interval' | 'maximum_interval', min: number, max: number, unit: string) => (
    <label>{label} <b>{clap[key].toFixed(2)}{unit}</b>
      <input type="range" min={min} max={max} step={0.05} value={clap[key]} onChange={(e) => change({ [key]: Number(e.target.value) })} />
    </label>
  );

  return (
    <fieldset className="panel">
      <legend>Double-clap activation</legend>
      <label className="check"><input type="checkbox" checked={clap.enabled} onChange={(e) => change({ enabled: e.target.checked })} /> Enable double-clap activation</label>
      <label className="check"><input type="checkbox" checked={clap.noise_filter} onChange={(e) => change({ noise_filter: e.target.checked })} /> Noise filtering</label>
      {range('Sensitivity', 'sensitivity', 0, 1, '')}
      {range('Minimum gap', 'minimum_interval', 0.1, 0.5, ' s')}
      {range('Maximum gap', 'maximum_interval', 0.5, 1.5, ' s')}
      <label>Clap microphone
        <select value={clap.microphone_device} onChange={(e) => change({ microphone_device: e.target.value })}>
          <option value="">System default</option>
          {microphones.map((m) => <option key={m}>{m}</option>)}
        </select>
      </label>
      <label className="check"><input type="checkbox" checked={settings?.start_with_windows ?? false} onChange={(e) => saveSettings({ start_with_windows: e.target.checked })} /> Start with Windows</label>
      <div className="row">
        <button type="button" onClick={() => api('/activation/test', 'POST').then(() => setTest({ at: Date.now() - 500, done: false })).catch(fail)}>Test clap detection</button>
        <span role="status">
          {!test ? '' : heard ? '✓ Double clap detected' : test.done ? 'No double clap detected' : 'Clap twice now…'}
        </span>
      </div>
      {status && !status.agent.running && <p className="warn">The background service is not running. Start it with <code>backend\run_agent.pyw</code>.</p>}
    </fieldset>
  );
}
