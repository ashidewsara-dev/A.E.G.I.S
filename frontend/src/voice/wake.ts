/** Wake word handling. Speech engines spell "Aegis" in several ways. */
const WAKE = /\b(?:hey |hi |ok |okay )?(?:a\.?e\.?g\.?i\.?s\.?|aegis|egis|ejis|aegus|ages is|a jis|jarvis)(?![a-z])[\s,.!?]*/i;

export const FOLLOW_UP_MS = 8000; // time to ask more without repeating the name

export type WakeResult =
  | { kind: "ignore" }
  | { kind: "awake" } // only the name was said
  | { kind: "send"; text: string };

export function parseWake(heard: string, awake: boolean): WakeResult {
  const match = WAKE.exec(heard);
  if (match) {
    const command = heard.slice(match.index + match[0].length).trim();
    return command ? { kind: "send", text: command } : { kind: "awake" };
  }
  return awake ? { kind: "send", text: heard } : { kind: "ignore" };
}
