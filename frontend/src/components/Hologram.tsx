import { useEffect, useRef } from "react";
import { energy } from "../voice/energy";

/*
 * Live hologram: your artwork (public/hologram.png) with moving rings, light
 * from the projector, scan lines, and a mouth that moves while speaking.
 * If you change the picture, update MOUTH to the new lip position (in pixels),
 * or set MOUTH to null.
 */
const MOUTH: { left: [number, number]; right: [number, number]; jaw: number; open: number } | null = {
  left: [501, 612],
  right: [600, 588],
  jaw: 46,
  open: 9,
};

const COLOURS: Record<string, string> = {
  standby: "70,170,255",
  listening: "90,255,200",
  thinking: "180,120,255",
  speaking: "110,220,255",
  error: "255,110,130",
};

export default function Hologram({ state }: { state: string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stateRef = useRef(state);

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const image = new Image();
    image.src = "/hologram.png";
    const figure = document.createElement("canvas");
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const sparks = Array.from({ length: 70 }, () => ({ x: Math.random() - 0.5, y: Math.random(), speed: 0.05 + Math.random() * 0.16 }));
    let frame = 0;
    let level = 0;
    let last = 0;

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw);
      if (now - last < 30) return; // about 30 frames a second is plenty
      last = now;
      if (!image.complete || !image.naturalWidth) return;
      const W = image.naturalWidth, H = image.naturalHeight;
      if (canvas.width !== W) {
        canvas.width = figure.width = W;
        canvas.height = figure.height = H;
      }
      const mode = stateRef.current;
      const rgb = COLOURS[mode] ?? COLOURS.standby;
      const t = still ? 0 : now / 1000;
      const target = energy(mode, now);
      level += (target - level) * (target > level ? 0.65 : 0.35);

      // The figure, with the lower lip and jaw moved down while speaking.
      const f = figure.getContext("2d")!;
      f.clearRect(0, 0, W, H);
      f.drawImage(image, 0, 0);
      if (MOUTH && mode === "speaking" && !still) {
        const [x0, y0] = MOUTH.left, [x1, y1] = MOUTH.right;
        for (let x = x0; x < x1; x++) {
          const along = (x - x0) / (x1 - x0);
          const y = y0 + (y1 - y0) * along + Math.sin(along * Math.PI) * 3;
          const gap = Math.sin(along * Math.PI) ** 1.4 * MOUTH.open * level;
          if (gap < 0.4) continue;
          f.drawImage(image, x, y, 1, MOUTH.jaw, x, y + gap, 1, MOUTH.jaw - gap);
          f.fillStyle = "rgba(22,8,30,0.9)";
          f.fillRect(x, y - 0.5, 1, gap + 0.5);
        }
      }

      ctx.clearRect(0, 0, W, H);
      const cx = W * 0.5;

      // Rotating rings behind the head.
      ctx.globalCompositeOperation = "source-over";
      [[0.31, 0.2, 1], [0.37, -0.13, 2], [0.44, 0.08, 3]].forEach(([radius, speed, n]) => {
        const r = W * radius * (1 + level * 0.045);
        ctx.strokeStyle = `rgba(${rgb},${0.2 + level * 0.45})`;
        ctx.lineWidth = n === 2 ? 7 : 2;
        ctx.setLineDash(n === 1 ? [3, 11] : []);
        for (let k = 0; k < 3; k++) {
          const start = t * speed * (mode === "thinking" ? 5 : 1) + (k * Math.PI * 2) / 3 + n;
          ctx.beginPath();
          ctx.arc(cx, H * 0.33, r, start, start + (n === 2 ? 0.45 : 1.55));
          ctx.stroke();
        }
      });
      ctx.setLineDash([]);

      const bob = Math.sin(t * 1.1) * 4;
      ctx.globalCompositeOperation = "screen";
      ctx.drawImage(figure, 0, bob);

      // Occasional hologram flicker: one thin slice slides sideways.
      if (!still && t % 4.7 < 0.14) {
        const y = H * (0.15 + ((t * 0.37) % 0.65));
        ctx.drawImage(figure, 0, y, W, 16, Math.sin(t * 90) * 9, y + bob, W, 16);
      }

      // Moving scan band, drawn only over the figure.
      ctx.globalCompositeOperation = "source-atop";
      const scan = ((t * 0.22) % 1.2) * H;
      const band = ctx.createLinearGradient(0, scan - 70, 0, scan + 10);
      band.addColorStop(0, `rgba(${rgb},0)`);
      band.addColorStop(1, `rgba(${rgb},0.2)`);
      ctx.fillStyle = band;
      ctx.fillRect(0, scan - 70, W, 80);

      // Projector light, rising sparks and pulses on the platform.
      ctx.globalCompositeOperation = "lighter";
      const base = H * 0.915;
      const glow = ctx.createRadialGradient(cx, base, 0, cx, base, W * (0.2 + level * 0.18));
      glow.addColorStop(0, `rgba(${rgb},${0.28 + level * 0.55})`);
      glow.addColorStop(1, `rgba(${rgb},0)`);
      ctx.fillStyle = glow;
      ctx.fillRect(0, H * 0.6, W, H * 0.4);
      for (const spark of sparks) {
        const rise = (spark.y + t * spark.speed * (1 + level * 2)) % 1;
        ctx.fillStyle = `rgba(${rgb},${(1 - rise) * (0.55 + level * 0.45)})`;
        ctx.fillRect(cx + spark.x * W * (0.35 + rise * 0.5), base - rise * H * 0.4, 3, 5 + level * 12);
      }
      for (let i = 0; i < 3; i++) {
        const grow = (t * (0.35 + level * 0.5) + i / 3) % 1;
        ctx.strokeStyle = `rgba(${rgb},${(1 - grow) * (0.35 + level * 0.6)})`;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.ellipse(cx, base, W * (0.08 + grow * 0.4), H * (0.012 + grow * 0.062), 0, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.globalCompositeOperation = "source-over";
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, []);

  return (
    <div className="hologram">
      <canvas ref={canvasRef} role="img" aria-label={`A.E.G.I.S. hologram, ${state}`} />
    </div>
  );
}
