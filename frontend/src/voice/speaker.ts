/**
 * Speaks a streamed answer while it is still being generated.
 * Feed it text with push(), call end() when the stream finishes,
 * and stop() to silence it immediately.
 */

export type SpeakerEvents = {
  onStart: () => void; // first audio of an answer has begun
  onIdle: () => void; // whole answer has been spoken
  onWord?: () => void; // the voice began another word
};

const FIRST_MIN = 12; // earliest comma break for the first phrase
const FIRST_MAX = 40; // force the first phrase out after this many characters
const LATER_MAX = 180; // long sentences are split (Chrome stalls on long ones)
const START_LIMIT_MS = 4000;

/** Remove Markdown symbols so they are not read aloud. */
export function cleanForSpeech(text: string): string {
  return text
    .replace(/```[\s\S]*?(```|$)/g, " Code is shown on screen. ")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "link")
    .replace(/^\s*(#{1,6}|[-*+>])\s+/gm, "")
    .replace(/[*_`#|]+/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** Cut the next speakable phrase from the buffer, or return null to wait. */
export function nextChunk(buffer: string, first: boolean): [string, string] | null {
  const cut = (at: number): [string, string] => [buffer.slice(0, at), buffer.slice(at)];

  // End of sentence followed by space. "3.5" and list numbers like "1." do not count.
  const sentence = /(?<!^\s*\d+)(?<!\n\s*\d+)[.!?。！？](?=\s)|\n/g;
  for (let m = sentence.exec(buffer); m; m = sentence.exec(buffer)) {
    const end = m.index + m[0].length;
    if (end <= LATER_MAX && buffer.slice(0, end).trim()) return cut(end);
  }

  if (first) {
    const pause = /[,;:](?=\s)/g;
    for (let m = pause.exec(buffer); m; m = pause.exec(buffer)) {
      if (m.index >= FIRST_MIN) return cut(m.index + 1);
    }
  }

  const max = first ? FIRST_MAX : LATER_MAX;
  if (buffer.length > max) {
    const space = buffer.lastIndexOf(" ", max);
    if (space >= FIRST_MIN) return cut(space);
  }
  return null;
}

function pickVoice(): SpeechSynthesisVoice | undefined {
  const english = window.speechSynthesis
    .getVoices()
    .filter((v) => v.lang.toLowerCase().startsWith("en"));
  // Installed (offline) voices start much sooner than online ones.
  const local = english.filter((v) => v.localService);
  const pool = local.length ? local : english;
  return pool.find((v) => /\b(david|mark|george|daniel|james|guy)\b/i.test(v.name)) ?? pool[0];
}

export class Speaker {
  muted = false;
  private buffer = "";
  private queue: string[] = [];
  private current: SpeechSynthesisUtterance | null = null; // keeps Chrome from discarding it
  private generation = 0;
  private chunks = 0;
  private started = false;
  private ended = false;
  private watchdog: number | undefined;
  private events: SpeakerEvents;

  constructor(events: SpeakerEvents) {
    this.events = events;
    if ("speechSynthesis" in window) window.speechSynthesis.getVoices(); // preload list
  }

  stop() {
    this.generation += 1;
    window.clearTimeout(this.watchdog);
    this.buffer = "";
    this.queue = [];
    this.current = null;
    this.chunks = 0;
    this.started = false;
    this.ended = false;
    window.speechSynthesis?.cancel();
  }

  push(text: string) {
    this.buffer += text;
    this.drain();
    this.play();
  }

  end() {
    this.ended = true;
    this.drain();
    this.enqueue(this.buffer);
    this.buffer = "";
    this.play();
  }

  private drain() {
    // Hold back an unfinished code block until its closing fence arrives.
    if ((this.buffer.match(/```/g)?.length ?? 0) % 2 === 1) return;
    this.buffer = this.buffer.replace(/```[\s\S]*?```/g, " Code is shown on screen. ");
    let next = nextChunk(this.buffer, this.chunks === 0);
    while (next) {
      this.enqueue(next[0]);
      this.buffer = next[1].replace(/^ +/, "");
      next = nextChunk(this.buffer, this.chunks === 0);
    }
  }

  private enqueue(raw: string) {
    const text = cleanForSpeech(raw);
    if (!/[\p{L}\p{N}]/u.test(text)) return;
    this.queue.push(text);
    this.chunks += 1;
  }

  private play() {
    if (this.current) return;
    if (this.muted || !("speechSynthesis" in window)) this.queue = [];

    const text = this.queue.shift();
    if (text === undefined) {
      if (this.ended) {
        this.ended = false;
        this.events.onIdle();
      }
      return;
    }

    const generation = this.generation;
    const utterance = new SpeechSynthesisUtterance(text);
    const voice = pickVoice();
    if (voice) utterance.voice = voice;
    utterance.lang = voice?.lang ?? "en-US";
    utterance.rate = 1.05;
    utterance.pitch = 0.9;

    const finish = () => {
      if (generation !== this.generation || this.current !== utterance) return;
      window.clearTimeout(this.watchdog);
      this.current = null;
      this.play();
    };
    // If the browser never reports progress, move on instead of freezing.
    const guard = (ms: number) => {
      window.clearTimeout(this.watchdog);
      this.watchdog = window.setTimeout(() => {
        window.speechSynthesis.cancel();
        finish();
      }, ms);
    };

    utterance.onstart = () => {
      if (generation !== this.generation) return;
      guard(5000 + text.length * 150);
      if (!this.started) {
        this.started = true;
        this.events.onStart();
      }
    };
    utterance.onboundary = () => this.events.onWord?.();
    utterance.onend = finish;
    utterance.onerror = finish;

    this.current = utterance;
    guard(START_LIMIT_MS);
    window.speechSynthesis.resume();
    window.speechSynthesis.speak(utterance);
  }
}
