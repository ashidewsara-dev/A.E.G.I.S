import { describe, expect, it } from 'vitest';
import { initial, reducer } from './reducer';

const run = (events: any[]) => events.reduce(reducer, initial);

describe('assistant store', () => {
  it('joins streamed text and replaces it with the final answer', () => {
    const s = run([{ type: 'user', text: 'hi' }, { type: 'delta', text: 'Hel' }, { type: 'delta', text: 'lo' }]);
    expect(s.messages[1].content).toBe('Hello');
    const done = reducer(s, { type: 'final', text: 'Hello', provider: 'openai' });
    expect(done.messages).toHaveLength(2);
  });
  it('keeps partial text when an error follows', () => {
    const s = run([{ type: 'delta', text: 'Part' }, { type: 'final', text: 'cut off', error: true }]);
    expect(s.messages.map((m: { content: string }) => m.content)).toEqual(['Part', 'cut off']);
  });
});
