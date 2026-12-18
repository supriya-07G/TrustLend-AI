import { useState, useEffect } from "react";
import {
  Landmark,
  Files,
  Wallet,
  ShieldCheck,
  Pause,
  Play,
} from "lucide-react";

function Counter({ value }: { value: number }) {
  const [display, set] = useState(value);
  useEffect(() => {
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0;
    const start = performance.now();
    function tick(time: number) {
      const t = motion.matches
        ? 1
        : Math.min(1, Math.max(0, (time - start) / 920));
      set(Math.round(value * (1 - (1 - t) ** 3)));
      if (t < 1) frame = requestAnimationFrame(tick);
    }
    tick(start);
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return <>{display.toLocaleString("en-IN")}</>;
}

export default function FinanceScene({ role, loans }) {
  const [paused, pause] = useState(false);
  const oversight = role === "admin" || role === "auditor";
  const review = loans.filter((l) => l.status === "UNDER_REVIEW");
  const outstanding = loans
    .filter((l) => l.status === "ACTIVE")
    .reduce((n, l) => n + l.balance, 0);
  const [Icon, title, total] =
    role === "auditor"
      ? ([
          ShieldCheck,
          "Recorded events",
          loans.reduce((n, l) => n + l.events.length, 0),
        ] as const)
      : role === "admin"
        ? ([
            Files,
            "Documents stored",
            loans.reduce((n, l) => n + l.documents.length, 0),
          ] as const)
        : role === "lender"
          ? ([
              Landmark,
              "Awaiting decision",
              review.reduce((n, l) => n + l.requested_amount, 0),
            ] as const)
          : ([Wallet, "Outstanding balance", outstanding] as const);
  return (
    <>
      <div
        className={"visual " + (role || "welcome") + (paused ? " paused" : "")}
      >
        <div className="scene" aria-hidden="true">
          <svg viewBox="0 0 768 512" fill="none" stroke="#91ffff">
            {role === "lender" || role === "auditor" ? (
              <g>
                {[32, 50, 38, 72, 92, 125, 167].map((h, i) => (
                  <rect
                    key={i}
                    x={458 + i * 22}
                    y={278 - h}
                    width={10}
                    height={h}
                    fill="#64faff"
                    className="bar"
                    style={{ animationDelay: i * 0.13 + "s" }}
                  />
                ))}
                <path
                  className="trace"
                  pathLength="1"
                  d="M450 213 L486 196 L510 203 L545 155 L567 176 L604 86"
                />
              </g>
            ) : role === "borrower" ? (
              <g>
                <path
                  className="trace"
                  pathLength="1"
                  d="M239 347 Q310 323 338 328 T449 314 T608 300"
                />
                <circle className="spark" cx="416" cy="115" r="9" />
              </g>
            ) : role === "admin" ? (
              <path
                className="trace"
                pathLength="1"
                d="M100 423 H145 L170 380 H244 V336 H285 L308 293 H354 L411 288 L423 241 H465 L485 189 H541 L609 124"
              />
            ) : (
              <g transform="rotate(-14 390 220)">
                <ellipse
                  cx="390"
                  cy="220"
                  rx="300"
                  ry="194"
                  className="orbit"
                  pathLength="1"
                />
                <ellipse
                  cx="390"
                  cy="220"
                  rx="314"
                  ry="201"
                  className="orbit reverse"
                  pathLength="1"
                />
              </g>
            )}
            <g className="lights" fill="white" stroke="none">
              {Array.from({ length: 24 }, (_, i) => (
                <circle
                  key={i}
                  r={1 + (i % 3) * 0.55}
                  cx={30 + ((i * 137) % 700)}
                  cy={100 + ((i * 71) % 345)}
                  style={{
                    animationDelay: -i * 0.53 + "s",
                    animationDuration: 3 + (i % 4) + "s",
                  }}
                />
              ))}
            </g>
          </svg>
          <div className="nebula" />
          <div className="glint" />
          <div className="meteors">
            {[14, 33, 22, 52].map((top, i) => (
              <i
                key={top}
                style={{
                  top: top + "%",
                  left: 90 - i * 15 + "%",
                  animationDelay: -i * 2.4 + "s",
                }}
              />
            ))}
          </div>
        </div>
        <div className="curtain" aria-hidden="true">
          <svg viewBox="0 0 768 512">
            <text
              x="384"
              y="294"
              textAnchor="middle"
              textLength="700"
              lengthAdjust="spacingAndGlyphs"
            >
              {(role || "TrustLend").toUpperCase()}
            </text>
          </svg>
          <div className="ribbon">
            TRUSTLEND AI　 ✦　 TRUSTLEND AI　 ✦　 TRUSTLEND AI　 ✦　 TRUSTLEND
            AI
          </div>
        </div>
        {role && (
          <div className="readout">
            <Icon />
            <div>
              {title}
              <b>
                {!oversight && "₹"}
                <Counter value={total} />
              </b>
            </div>
          </div>
        )}
      </div>
      <button
        type="button"
        className="motion"
        aria-label={paused ? "Resume animation" : "Pause animation"}
        onClick={() => pause(!paused)}
      >
        {paused ? <Play /> : <Pause />}
      </button>
    </>
  );
}
