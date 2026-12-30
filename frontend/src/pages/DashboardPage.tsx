import { CheckSquare, NotebookPen, Zap } from 'lucide-react';
import Chat from '../components/Chat';
import Hologram from '../components/Hologram';
import SystemPanel from '../components/SystemPanel';
import { useAssistant } from '../context/AssistantContext';

export default function DashboardPage() {
  const { provider } = useAssistant();
  return (
    <div className="dashboard">
      <div className="stage">
        <Hologram />
        <h1>A.E.G.I.S.</h1>
        <p className="hint">{provider === 'openai' ? 'Last answer: OpenAI (online)' : provider === 'ollama' ? 'Last answer: Ollama (local)' : 'Ready when you are'}</p>
        <SystemPanel />
        <div className="row quick">
          <a className="button" href="#tasks"><CheckSquare size={16} /> Tasks</a>
          <a className="button" href="#notes"><NotebookPen size={16} /> Notes</a>
          <a className="button" href="#automation"><Zap size={16} /> Actions</a>
        </div>
      </div>
      <Chat />
    </div>
  );
}
