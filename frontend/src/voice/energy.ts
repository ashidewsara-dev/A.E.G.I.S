/** One shared "how loud is the conversation right now" signal for the animations. */
export const voice = {
  mic: 0, // microphone loudness, 0 to 1
  wordAt: -1000, // time of the last word started by the spoken answer
};

export function energy(state: string, now: number): number {
  if (state === "listening") return Math.min(1, voice.mic * 1.4);
  if (state === "speaking") {
    // Browsers do not expose the loudness of spoken output, so it is shaped
    // from syllable-like waves plus a kick at every word the voice reports.
    const t = now / 1000;
    const syllables = Math.abs(Math.sin(t * 9.5) * 0.7 + Math.sin(t * 15.3) * 0.3);
    const word = Math.max(0, 1 - (now - voice.wordAt) / 240);
    return Math.min(1, 0.12 + syllables * 0.55 + word * 0.35);
  }
  return 0;
}
