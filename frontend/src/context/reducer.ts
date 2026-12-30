import type { AssistantState, ChatMessage } from '../types';

export interface Store {
  state: AssistantState;
  detail: string;
  messages: ChatMessage[];
  provider: string;
  sending: string;
  streaming: boolean;
  revision: number;
}

export const initial: Store = { state: 'STANDBY', detail: '', messages: [], provider: '', sending: '', streaming: false, revision: 0 };

export function reducer(s: Store, e: { type: string; [k: string]: any }): Store {
  switch (e.type) {
    case 'state':
      return { ...s, state: e.state, detail: e.detail ?? '', sending: ['STANDBY', 'ERROR'].includes(e.state) ? '' : s.sending, streaming: e.state === 'STANDBY' ? false : s.streaming };
    case 'user':
      return { ...s, streaming: false, messages: [...s.messages, { role: 'user', content: e.text }] };
    case 'provider':
      return { ...s, sending: e.label, provider: e.provider };
    case 'delta': {
      const last = s.messages[s.messages.length - 1];
      const messages = s.streaming && last
        ? [...s.messages.slice(0, -1), { ...last, content: last.content + e.text }]
        : [...s.messages, { role: 'assistant' as const, content: e.text, provider: e.provider }];
      return { ...s, messages, streaming: true };
    }
    case 'final': {
      const message: ChatMessage = { role: 'assistant', content: e.text, provider: e.provider, error: e.error, confirmationId: e.confirmation_id, notice: e.notice };
      // a streamed answer is replaced by its final form; an error after partial text is added below it
      const base = s.streaming && !e.error ? s.messages.slice(0, -1) : s.messages;
      return { ...s, messages: [...base, message], streaming: false, sending: '', provider: e.provider };
    }
    case 'reminder':
      return { ...s, messages: [...s.messages, { role: 'assistant', content: e.text, provider: 'system' }] };
    case 'changed':
      return { ...s, revision: s.revision + 1 };
    case 'clear':
      return { ...s, messages: [], streaming: false };
    default:
      return s;
  }
}
