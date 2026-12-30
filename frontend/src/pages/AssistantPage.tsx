import Chat from '../components/Chat';
import { useAssistant } from '../context/AssistantContext';

export default function AssistantPage() {
  const { clearChat } = useAssistant();
  return (
    <div className="page tall">
      <div className="row spread"><h2>AI Assistant</h2><button onClick={clearChat}>New conversation</button></div>
      <Chat />
    </div>
  );
}
