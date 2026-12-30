import { useAssistant } from '../context/AssistantContext';

const Chip = ({ ok, label, title }: { ok: boolean | null; label: string; title?: string }) => (
  <span className="chip" title={title}><i className={ok === null ? '' : ok ? 'good' : 'bad'} />{label}</span>
);

export default function StatusIndicator() {
  const { state, status, connected } = useAssistant();
  if (!connected || !status) return <header className="status"><Chip ok={false} label="CONNECTION ERROR" title="Backend not reachable" /></header>;
  const standby = state === 'STANDBY' && status.agent.running ? 'BACKGROUND STANDBY' : state;
  const local = status.mode === 'local';
  return (
    <header className="status">
      <strong className={`state ${state.toLowerCase()}`}>{standby}</strong>
      <Chip ok={status.internet} label={status.internet ? 'ONLINE' : 'OFFLINE'} />
      {local ? <Chip ok={null} label="LOCAL MODE" /> : <Chip ok={status.openai.ok} label={`OpenAI · ${status.mode}`} title={status.openai.message} />}
      <Chip ok={status.ollama.ok} label="Ollama" title={status.ollama.message} />
      <Chip ok={status.agent.microphone} label="Clap mic" title={status.agent.message || (status.agent.running ? 'Listening for claps' : '')} />
    </header>
  );
}
