import { useEffect, useState } from 'react';
import ClapSettings from '../components/ClapSettings';
import PhonePairing from '../components/PhonePairing';
import { useAssistant } from '../context/AssistantContext';
import { useData } from '../hooks/useData';
import type { Settings } from '../types';

interface Devices { microphones: { id: string }[]; voices: string[]; tts_available: boolean }

function Text({ label, value, save, list }: { label: string; value: string; save: (v: string) => void; list?: string[] }) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  return (
    <label>{label}
      <input value={text} list={label} onChange={(e) => setText(e.target.value)} onBlur={() => text !== value && save(text)} />
      <datalist id={label}>{list?.map((v) => <option key={v} value={v} />)}</datalist>
    </label>
  );
}

export default function SettingsPage() {
  const { settings: s, saveSettings, status, refreshStatus } = useAssistant();
  const { data: devices } = useData<Devices>('/voice/devices');
  if (!s) return <p className="page">Loading…</p>;
  const microphones = devices?.microphones.map((m) => m.id) ?? [];
  const check = (key: keyof Settings, label: string) => (
    <label className="check"><input type="checkbox" checked={s[key] as boolean} onChange={(e) => saveSettings({ [key]: e.target.checked })} /> {label}</label>
  );
  const select = (key: keyof Settings, label: string, options: [string, string][]) => (
    <label>{label}
      <select value={String(s[key])} onChange={(e) => saveSettings({ [key]: e.target.value })}>
        {options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
      </select>
    </label>
  );
  const slider = (key: 'tts_rate' | 'tts_volume' | 'silence_seconds' | 'max_record_seconds', label: string, min: number, max: number, step = 1) => (
    <label>{label} <b>{s[key]}</b><input type="range" key={s[key]} min={min} max={max} step={step} defaultValue={s[key]} onPointerUp={(e) => saveSettings({ [key]: Number(e.currentTarget.value) })} onKeyUp={(e) => saveSettings({ [key]: Number(e.currentTarget.value) })} /></label>
  );

  return (
    <div className="page">
      <h2>Settings</h2>
      <div className="settings">
        <fieldset className="panel">
          <legend>AI</legend>
          {select('ai_mode', 'Operating mode', [['hybrid', 'Hybrid (OpenAI, then Ollama)'], ['online', 'Online only'], ['local', 'Local only']])}
          <Text label="OpenAI model" value={s.openai_model} save={(v) => saveSettings({ openai_model: v })} />
          <Text label="Ollama model" value={s.ollama_model} save={(v) => saveSettings({ ollama_model: v })} list={status?.ollama.models} />
          <p>API key: {s.api_key_configured ? 'configured' : 'not set. Add it to backend/.env and restart.'}</p>
          <p className="hint">OpenAI: {status?.openai.message}<br />Ollama: {status?.ollama.message}</p>
          <button type="button" onClick={() => refreshStatus(true)}>Test connections</button>
        </fieldset>
        <fieldset className="panel">
          <legend>Voice</legend>
          {select('mic_device', 'Command microphone', [['', 'System default'], ...microphones.map((m): [string, string] => [m, m])])}
          {check('tts_enabled', 'Speak responses')}
          {select('tts_voice', 'Voice', [['', 'Automatic (male if installed)'], ...(devices?.voices ?? []).map((v): [string, string] => [v, v])])}
          {devices && !devices.tts_available && <p className="warn">Speech output is not available on this system.</p>}
          {slider('tts_rate', 'Speed', -10, 10)}
          {slider('tts_volume', 'Volume', 0, 100)}
          {select('stt_model', 'Recognition model', [['tiny.en', 'tiny.en (fastest)'], ['base.en', 'base.en'], ['small.en', 'small.en (slower)'], ['base', 'base (multilingual)'], ['small', 'small (multilingual)'], ['tiny', 'tiny (multilingual)']])}
          {slider('silence_seconds', 'Silence that ends speech (s)', 0.5, 3, 0.1)}
          {slider('max_record_seconds', 'Longest recording (s)', 5, 60)}
        </fieldset>
        <ClapSettings microphones={microphones} />
        <PhonePairing />
        <fieldset className="panel">
          <legend>Application</legend>
          {select('theme', 'Theme', [['blue', 'Electric blue'], ['violet', 'Violet'], ['crimson', 'Crimson']])}
          {check('open_on_start', 'Open the dashboard when the service starts')}
          {check('history_enabled', 'Save conversation history')}
          {check('reminders_enabled', 'Task reminders')}
        </fieldset>
      </div>
    </div>
  );
}
