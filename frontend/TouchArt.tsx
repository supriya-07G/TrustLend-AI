import { useEffect, useRef } from "react";
import { hands } from "./hands";

const icons = [
  ["0111100", "1000010", "1000010", "1000010", "0111100", "0000110", "0000011"],
  ["0111110", "0100010", "0111110", "0100010", "0111110", "0100010", "0111110"],
  ["1111111", "1000001", "1010101", "1000001", "1111111", "0110000", "0100000"],
  ["1111111", "1000001", "0100010", "0011100", "0001000", "0001000", "0000000"],
  ["0000001", "0000011", "0000110", "1001100", "1111000", "0110000", "0000000"],
].map((rows) =>
  rows.flatMap((row, y) =>
    [...row].flatMap((bit, x) =>
      bit === "1" ? [[x * 17 + 470, y * 17 + 123]] : [],
    ),
  ),
);

export default function TouchArt({
  lender,
  paused,
}: {
  lender: boolean;
  paused: boolean;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0,
      start = performance.now(),
      hit = -5000,
      px = 0,
      py = 0,
      step = 2;
    function touch(event: PointerEvent) {
      const box = canvas.getBoundingClientRect();
      px = ((event.clientX - box.left) * 1056) / box.width;
      py = ((event.clientY - box.top) * 704) / box.height;
      hit = performance.now();
      if (event.type === "pointerdown") {
        step = (step + 1) % icons.length;
        start = hit;
      }
      if (!frame && !paused && !motion.matches)
        frame = requestAnimationFrame(draw);
    }
    function draw(now: number) {
      frame = 0;
      const active = !paused && !motion.matches;
      const t = active ? Math.max(0, now - start) : 0;
      const fade = active ? Math.max(0, 1 - (now - hit) / 850) : 0;
      ctx.clearRect(0, 0, 1056, 704);
      function glow(x: number, y: number, r: number, color: string) {
        const g = ctx.createRadialGradient(x, y, 0, x, y, r);
        g.addColorStop(0, color);
        g.addColorStop(1, "transparent");
        ctx.fillStyle = g;
        ctx.fillRect(x - r, y - r, r * 2, r * 2);
      }
      if (lender) {
        glow(520, 175, 228, "#30e29052");
        const wave = ((t * 0.36) % 1400) - 140;
        for (const [x, y, r, g, b] of hands) {
          const dy = y - 250 - py,
            dx = x - px;
          const power = Math.max(0, 1 - Math.hypot(dx, dy) / 140) * fade;
          const light = Math.max(
            power,
            Math.max(0, 1 - Math.abs(x - wave) / 75),
          );
          ctx.fillStyle = "rgb(" + r + "," + g + "," + b + ")";
          ctx.beginPath();
          ctx.arc(
            x + dx * power * 0.55,
            y - 250 + dy * power * 0.55,
            1.95 + light * 1.3,
            0,
            Math.PI * 2,
          );
          ctx.fill();
        }
        const index = (step + Math.floor(t / 1550)) % icons.length;
        const a = icons[index],
          b = icons[(index + 1) % icons.length];
        const u = Math.max(0, ((t % 1550) - 1100) / 450),
          mix = u * u * (3 - 2 * u);
        ctx.shadowBlur = 15;
        ctx.shadowColor = "#80ff73";
        for (let i = 0; i < Math.max(a.length, b.length); i++) {
          const [x, y] = a[i % a.length],
            [X, Y] = b[i % b.length];
          ctx.fillStyle = x + y < 695 ? "#c5ff52" : "#64ffbc";
          ctx.beginPath();
          ctx.roundRect(
            x + (X - x) * mix - 8,
            y +
              (Y - y) * mix -
              8 +
              Math.sin(t / 310 + i) * 22 * Math.sin(Math.PI * u),
            16,
            16,
            3,
          );
          ctx.fill();
        }
        ctx.shadowBlur = 0;
      }
      if (fade > 0) {
        ctx.globalCompositeOperation = "lighter";
        ctx.globalAlpha = fade;
        glow(px, py, 140, lender ? "#bcff8099" : "#65ffef99");
        for (let i = 0; i < 44; i++) {
          const radius = (1 - fade) * 160 * (0.35 + (i % 8) / 10);
          ctx.fillStyle = i % 2 ? "#fff" : "#adff74";
          ctx.fillRect(
            px + Math.cos(i * 2.4) * radius,
            py + Math.sin(i * 2.4) * radius,
            5 * fade,
            5 * fade,
          );
        }
        ctx.globalCompositeOperation = "source-over";
        ctx.globalAlpha = 1;
      }
      if (active && (lender || fade > 0)) frame = requestAnimationFrame(draw);
    }
    function reset() {
      cancelAnimationFrame(frame);
      draw(performance.now());
    }
    motion.addEventListener("change", reset);
    canvas.addEventListener("pointerdown", touch);
    canvas.addEventListener("pointermove", touch);
    reset();
    return () => {
      cancelAnimationFrame(frame);
      motion.removeEventListener("change", reset);
      canvas.removeEventListener("pointerdown", touch);
      canvas.removeEventListener("pointermove", touch);
    };
  }, [paused, lender]);
  return (
    <canvas
      ref={ref}
      width={1056}
      height={704}
      aria-hidden="true"
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: lender ? "auto" : "100%",
        background: lender ? "#020503" : "transparent",
      }}
    />
  );
}
