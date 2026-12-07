import { useEffect, useRef } from "react";
import { energy } from "../voice/energy";

/** Sound bars that follow the microphone and the spoken answer. */
export default function Wave({ state, flip = false }: { state: string; flip?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const stateRef = useRef(state);

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  useEffect(() => {
    let frame = 0;
    const draw = (now: number) => {
      const level = energy(stateRef.current, now);
      Array.from(ref.current?.children ?? []).forEach((bar, i) => {
        const position = flip ? 27 - i : i;
        const shape = Math.sin((position / 27) * Math.PI);
        const wobble = Math.abs(Math.sin(now / 130 + i * 1.7) * Math.sin(now / 290 + i * 0.6));
        (bar as HTMLElement).style.height = `${3 + shape * (4 * wobble + level * 44 * (0.35 + wobble))}px`;
      });
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [flip]);

  return (
    <div ref={ref} className="bars" aria-hidden="true">
      {Array.from({ length: 28 }, (_, i) => <span key={i} />)}
    </div>
  );
}
