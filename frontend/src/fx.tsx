// Motion layer: blockchain network backdrop, count-ups, typewriter, risk gauge, scan effects.
import { useEffect, useRef, useState } from "react";

const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Living network of blocks and links; packets travel between nodes like transactions. */
export function ChainBackdrop({ intensity = 1 }: { intensity?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    let w = 0, h = 0, frame = 0, mx = 0.5, my = 0.5;
    const dpr = Math.min(devicePixelRatio || 1, 2);
    type Node = { x: number; y: number; vx: number; vy: number; s: number; hue: number; phase: number };
    let nodes: Node[] = [];
    type Packet = { a: number; b: number; t: number; speed: number; hue: number };
    let packets: Packet[] = [];
    function resize() {
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const count = Math.round(Math.min(70, (w * h) / 22000) * intensity);
      nodes = Array.from({ length: count }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        vx: (Math.random() - 0.5) * 0.25,
        vy: (Math.random() - 0.5) * 0.25,
        s: 3 + Math.random() * 5,
        hue: Math.random() < 0.6 ? 188 : Math.random() < 0.5 ? 265 : 152,
        phase: Math.random() * Math.PI * 2,
      }));
      packets = [];
    }
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    const move = (e: PointerEvent) => {
      mx = e.clientX / innerWidth;
      my = e.clientY / innerHeight;
    };
    addEventListener("pointermove", move);
    const still = reduced();
    function hex(x: number, y: number, r: number) {
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (Math.PI / 3) * i + Math.PI / 6;
        ctx.lineTo(x + r * Math.cos(a), y + r * Math.sin(a));
      }
      ctx.closePath();
    }
    function draw(time: number) {
      ctx.clearRect(0, 0, w, h);
      const ox = (mx - 0.5) * 18, oy = (my - 0.5) * 18;
      const link = 150;
      for (const n of nodes) {
        if (!still) {
          n.x += n.vx;
          n.y += n.vy;
          if (n.x < -20) n.x = w + 20;
          if (n.x > w + 20) n.x = -20;
          if (n.y < -20) n.y = h + 20;
          if (n.y > h + 20) n.y = -20;
        }
      }
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const a = nodes[i], b = nodes[j];
          const d = Math.hypot(a.x - b.x, a.y - b.y);
          if (d < link) {
            ctx.strokeStyle = `hsla(195, 90%, 60%, ${0.16 * (1 - d / link)})`;
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(a.x + ox, a.y + oy);
            ctx.lineTo(b.x + ox, b.y + oy);
            ctx.stroke();
            if (!still && Math.random() < 0.0009 && packets.length < 26)
              packets.push({ a: i, b: j, t: 0, speed: 0.008 + Math.random() * 0.012, hue: a.hue });
          }
        }
      }
      packets = packets.filter((p) => {
        const a = nodes[p.a], b = nodes[p.b];
        if (!a || !b) return false;
        p.t += p.speed;
        const x = a.x + (b.x - a.x) * p.t + ox, y = a.y + (b.y - a.y) * p.t + oy;
        const g = ctx.createRadialGradient(x, y, 0, x, y, 9);
        g.addColorStop(0, `hsla(${p.hue}, 100%, 70%, .95)`);
        g.addColorStop(1, `hsla(${p.hue}, 100%, 60%, 0)`);
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(x, y, 9, 0, Math.PI * 2);
        ctx.fill();
        return p.t < 1;
      });
      for (const n of nodes) {
        const pulse = still ? 0.5 : 0.5 + 0.5 * Math.sin(time / 900 + n.phase);
        hex(n.x + ox, n.y + oy, n.s + pulse * 1.5);
        ctx.fillStyle = `hsla(${n.hue}, 90%, 60%, ${0.08 + pulse * 0.1})`;
        ctx.fill();
        ctx.strokeStyle = `hsla(${n.hue}, 95%, 65%, ${0.35 + pulse * 0.35})`;
        ctx.lineWidth = 1.2;
        ctx.stroke();
      }
      if (!still) frame = requestAnimationFrame(draw);
    }
    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      ro.disconnect();
      removeEventListener("pointermove", move);
    };
  }, [intensity]);
  return <canvas ref={ref} className="chain-backdrop" aria-hidden="true" />;
}

export function CountUp({ value, format = (n: number) => Math.round(n).toLocaleString("en-IN"), ms = 900 }:
  { value: number; format?: (n: number) => string; ms?: number }) {
  const [v, set] = useState(reduced() ? value : 0);
  const from = useRef(0);
  useEffect(() => {
    if (reduced()) return set(value);
    let raf = 0;
    const start = performance.now(), a = from.current;
    const tick = (t: number) => {
      const k = Math.min(1, (t - start) / ms);
      const e = 1 - (1 - k) ** 3;
      set(a + (value - a) * e);
      if (k < 1) raf = requestAnimationFrame(tick);
      else from.current = value;
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value]);
  return <>{format(v)}</>;
}

export function Typewriter({ text, speed = 12 }: { text: string; speed?: number }) {
  const [n, setN] = useState(reduced() ? text.length : 0);
  useEffect(() => {
    if (reduced()) return setN(text.length);
    setN(0);
    const id = setInterval(() => setN((k) => (k >= text.length ? (clearInterval(id), k) : k + 2)), speed);
    return () => clearInterval(id);
  }, [text]);
  return (
    <span>
      {text.slice(0, n)}
      {n < text.length && <span className="caret">▍</span>}
    </span>
  );
}

/** Animated ring showing the calibrated simulated risk probability (accepts 0..1 prob or 0..100 pct). */
export function RiskGauge({ score, category }: { score: number; category: string }) {
  const pctScore = score >= 0 && score <= 1.0 ? score * 100.0 : score;
  const r = 58, c = 2 * Math.PI * r;
  const [shown, setShown] = useState(reduced() ? pctScore : 0);
  useEffect(() => {
    const id = requestAnimationFrame(() => setShown(pctScore));
    return () => cancelAnimationFrame(id);
  }, [pctScore]);
  const frac = Math.max(0.02, Math.min(1, shown / 100));
  const color = category === "LOW" ? "var(--ok)" : category === "MEDIUM" ? "var(--warn)" : "var(--bad)";
  return (
    <div className="gauge">
      <svg viewBox="0 0 140 140">
        <circle cx="70" cy="70" r={r} className="gauge-track" />
        <circle cx="70" cy="70" r={r} className="gauge-fill" stroke={color}
          strokeDasharray={c} strokeDashoffset={c * (1 - frac)} />
      </svg>
      <div className="gauge-text">
        <b style={{ color }}><CountUp value={pctScore} format={(n) => (pctScore > 0 && pctScore < 0.1 ? n.toFixed(4) + "%" : n.toFixed(2) + "%")} /></b>
        <small>sim. default prob.</small>
        <span className={"pill " + category.toLowerCase()}>{category}</span>
      </div>
    </div>
  );
}

/** Shows a brief "block mined" animation over its children while `active`. */
export function MineFlash({ active }: { active: boolean }) {
  if (!active) return null;
  return (
    <div className="mine-flash" aria-hidden="true">
      {Array.from({ length: 12 }, (_, i) => (
        <i key={i} style={{ ["--i" as any]: i }} />
      ))}
    </div>
  );
}
