import { FormEvent, useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import { Mic, Send, Square } from 'lucide-react';
import { useAssistant } from '../context/AssistantContext';
import { listen, stop } from '../services/voice';

const NAMES: Record<string, string> = { openai: 'OpenAI · online', ollama: 'Ollama · local', system: 'Direct action' };

export default function Chat() {
  const { messages, send, confirm, sending, state, fail, detail } = useAssistant();
  const [text, setText] = useState('');
  const list = useRef<HTMLDivElement>(null);
  const active = state !== 'STANDBY' && state !== 'ERROR';
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight }); }, [messages]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (text.trim()) send(text.trim());
    setText('');
  };

  return (
    <section className="chat panel" aria-label="Conversation">
      <div className="messages" aria-live="polite" ref={list}>
        {!messages.length && <p className="hint">Clap twice, press the microphone, or type. Try “add a task to revise tomorrow”.</p>}
        {messages.map((m, i) => (
          <motion.div key={i} className={`message ${m.role} ${m.error ? 'bad' : ''}`} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
            {m.content}
            {m.role === 'assistant' && m.provider && <small>{NAMES[m.provider] ?? m.provider}</small>}
            {m.notice && <small>{m.notice}</small>}
            {m.confirmationId && i === messages.length - 1 && (
              <div className="row">
                <button className="primary" onClick={() => confirm(m.confirmationId!, true)}>Confirm</button>
                <button onClick={() => confirm(m.confirmationId!, false)}>Cancel</button>
              </div>
            )}
          </motion.div>
        ))}
      </div>
      <div className="note-line">{sending || detail}</div>
      <form onSubmit={submit} className="row">
        <button type="button" className={`icon ${state === 'LISTENING' ? 'live' : ''}`} aria-label={active ? 'Stop' : 'Start listening'}
          onClick={() => (active ? stop() : listen()).catch(fail)}>
          {active ? <Square size={18} /> : <Mic size={18} />}
        </button>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type an instruction" aria-label="Instruction" maxLength={8000} />
        <button className="icon primary" aria-label="Send"><Send size={18} /></button>
      </form>
    </section>
  );
}
