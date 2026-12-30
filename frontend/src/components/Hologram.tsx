import { useEffect, useRef } from 'react';
import { useAssistant } from '../context/AssistantContext';

// [height, half-width, half-depth] of a head, from crown to base of neck
const PROFILE = [[1.3, 0.05, 0.05], [1.2, 0.48, 0.55], [0.95, 0.73, 0.85], [0.6, 0.84, 0.95], [0.25, 0.83, 0.93],
  [-0.05, 0.78, 0.88], [-0.35, 0.72, 0.82], [-0.65, 0.6, 0.76], [-0.9, 0.42, 0.66], [-1.05, 0.24, 0.52],
  [-1.15, 0.33, 0.34], [-1.45, 0.34, 0.34], [-1.65, 0.62, 0.45]];

type P = [number, number, number];

function surface(y: number, angle: number): P {
  let i = PROFILE.findIndex((p) => p[0] <= y);
  i = Math.max(1, i < 0 ? PROFILE.length - 1 : i);
  const [a, b] = [PROFILE[i - 1], PROFILE[i]];
  const t = (a[0] - y) / (a[0] - b[0] || 1);
  const w = a[1] + (b[1] - a[1]) * t;
  let d = a[2] + (b[2] - a[2]) * t;
  const front = Math.max(0, Math.cos(angle));
  const near = (cy: number, ca: number, sy: number, sa: number) =>
    Math.exp(-(((y - cy) / sy) ** 2) - ((Math.abs(angle) - ca) / sa) ** 2);
  d += front * (0.3 * near(-0.22, 0, 0.17, 0.13) + 0.07 * near(0.3, 0.35, 0.1, 0.5) - 0.13 * near(0.1, 0.4, 0.13, 0.22));
  return [Math.sin(angle) * w, y, Math.cos(angle) * d];
}

const RINGS = Array.from({ length: 34 }, (_, r) => 1.3 - r * 0.0888)
  .map((y) => Array.from({ length: 49 }, (_, i) => surface(y, (i / 48) * Math.PI * 2 - Math.PI)));
const MERIDIANS = Array.from({ length: 24 }, (_, m) =>
  Array.from({ length: 34 }, (_, r) => surface(1.3 - r * 0.0888, (m / 24) * Math.PI * 2 - Math.PI)));

const COLOURS = { STANDBY: '', LISTENING: '#2ee6ff', PROCESSING: '#9b7bff', THINKING: '#a96bff', SPEAKING: '#5aa8ff', ERROR: '#ff4d6d' };

export default function Hologram() {
  const { state, level } = useAssistant();
  const canvas = useRef<HTMLCanvasElement>(null);
  const current = useRef(state);
  current.current = state;

  useEffect(() => {
    const el = canvas.current!;
    const ctx = el.getContext('2d')!;
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    // optional custom face: put face.png in frontend/public and rebuild
    let face: HTMLImageElement | null = null;
    const image = new Image();
    image.onload = () => { face = image; };
    image.src = '/face.png';
    let frame = 0;
    let last = 0;

    const draw = (ms: number) => {
      frame = requestAnimationFrame(draw);
      if (ms - last < 33 || document.hidden) return; // 30 fps is plenty for Intel UHD
      last = ms;
      const s = current.current;
      const t = still ? 0 : ms / 1000;
      const size = el.clientWidth;
      const ratio = Math.min(devicePixelRatio, 1.5);
      if (el.width !== Math.round(size * ratio)) el.width = el.height = Math.round(size * ratio);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, size, size);
      const colour = COLOURS[s] || getComputedStyle(el).getPropertyValue('--accent').trim() || '#3d8bff';
      const voice = s === 'LISTENING' ? level.current : 0;
      const talk = s === 'SPEAKING' ? Math.abs(Math.sin(t * 9) * Math.sin(t * 3.7)) : 0;
      const yaw = Math.sin(t * (s === 'THINKING' ? 1.6 : 0.5)) * 0.32;
      const c = size / 2;
      const scale = size * 0.245;
      const project = ([x, y, z]: P) => {
        const rx = x * Math.cos(yaw) + z * Math.sin(yaw);
        const rz = -x * Math.sin(yaw) + z * Math.cos(yaw);
        const k = 4 / (4 - rz);
        return [c + rx * scale * k, c - (y + 0.08) * scale * k, rz] as const;
      };
      const path = (points: P[], alpha: number, width = 1) => {
        for (const front of [false, true]) {
          ctx.beginPath();
          for (let i = 1; i < points.length; i++) {
            const a = project(points[i - 1]);
            const b = project(points[i]);
            if ((a[2] + b[2] > 0) !== front) continue;
            ctx.moveTo(a[0], a[1]);
            ctx.lineTo(b[0], b[1]);
          }
          ctx.strokeStyle = colour;
          ctx.globalAlpha = front ? alpha : alpha * 0.25;
          ctx.lineWidth = width;
          ctx.stroke();
        }
      };

      const glow = ctx.createRadialGradient(c, c, 0, c, c, c);
      glow.addColorStop(0, colour + '40');
      glow.addColorStop(1, colour + '00');
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, size, size);

      if (face) {
        ctx.globalAlpha = 0.9 + talk * 0.1;
        const k = 0.72 + talk * 0.015;
        ctx.drawImage(face, c - (size * k) / 2, c - (size * k) / 2, size * k, size * k);
      } else {
        const scan = 1.4 - ((t * (s === 'THINKING' ? 1.4 : 0.45)) % 3.1);
        for (const ring of RINGS) path(ring, Math.abs(ring[0][1] - scan) < 0.07 ? 0.95 : 0.28);
        for (const line of MERIDIANS) path(line, 0.14);
        for (const side of [-1, 1]) {
          const eye = Array.from({ length: 17 }, (_, i): P => {
            const a = (i / 16) * Math.PI * 2;
            return [side * 0.32 + Math.cos(a) * 0.15, 0.1 + Math.sin(a) * 0.05, 0.86];
          });
          path(eye, 1, 1.6);
          const [ex, ey] = project([side * 0.32, 0.1, 0.87]);
          ctx.globalAlpha = 0.9;
          ctx.fillStyle = colour;
          ctx.beginPath();
          ctx.arc(ex, ey, size * 0.006, 0, 7);
          ctx.fill();
          path([[side * 0.14, 0.27, 0.95], [side * 0.34, 0.33, 0.92], [side * 0.52, 0.27, 0.8]], 0.8, 1.4);
        }
        for (const lip of [0.035 + talk * 0.02, -0.035 - talk * 0.09]) {
          path(Array.from({ length: 13 }, (_, i): P => {
            const u = i / 6 - 1;
            return [u * 0.27, -0.56 + lip * (1 - u * u), 0.84 - u * u * 0.12];
          }), 0.95, 1.5);
        }
      }

      ctx.strokeStyle = colour;
      const speed = s === 'THINKING' || s === 'PROCESSING' ? 1.8 : 0.25;
      [0.43, 0.47].forEach((r, i) => {
        ctx.globalAlpha = 0.6 - i * 0.25;
        ctx.lineWidth = 2 - i;
        for (let k = 0; k < 3; k++) {
          const a = t * speed * (i ? -1 : 1) + (k * Math.PI * 2) / 3;
          ctx.beginPath();
          ctx.arc(c, c, size * r * (1 + voice * 0.08), a, a + 1.4);
          ctx.stroke();
        }
      });
      if (s === 'LISTENING' || s === 'SPEAKING') {
        for (let i = 0; i < 64; i++) {
          const a = (i / 64) * Math.PI * 2;
          const h = (voice || talk * 0.5) * size * 0.035 * Math.abs(Math.sin(i * 2.3 + t * 7));
          ctx.globalAlpha = 0.8;
          ctx.beginPath();
          ctx.moveTo(c + Math.cos(a) * size * 0.395, c + Math.sin(a) * size * 0.395);
          ctx.lineTo(c + Math.cos(a) * (size * 0.4 + h), c + Math.sin(a) * (size * 0.4 + h));
          ctx.stroke();
        }
      }
      ctx.globalAlpha = 1;
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [level]);

  return <canvas ref={canvas} className="hologram" role="img" aria-label={`Assistant hologram, ${state.toLowerCase()}`} />;
}
