import { Fingerprint, Blocks, FileSearch, Brain, Database, ScrollText, ArrowRight, Lock } from "lucide-react";
import { PORTAL_DEFS } from "./portalDefs";

const TECH = [
  { icon: <Fingerprint size={18} />, label: "Digital identity", note: "Ed25519 signed sessions + role checks" },
  { icon: <Blocks size={18} />, label: "Blockchain ledger", note: "Hardhat EVM + hash-linked audit trail" },
  { icon: <ScrollText size={18} />, label: "Smart contract", note: "Lending.sol enforces every stage" },
  { icon: <Brain size={18} />, label: "Explainable AI", note: "XGBoost borrower & lender risk models" },
  { icon: <FileSearch size={18} />, label: "GenAI verification", note: "Evidence-grounded document checks" },
  { icon: <Database size={18} />, label: "IPFS storage", note: "Helia UnixFS, content IDs + SHA-256" },
];

export default function Portals({ health, returning }: { health: any; returning?: boolean }) {
  return (
    <div className="login">
      <header className="login-hero">
        <div className="eyebrow"><span className="dot live" /> FinChain Forge 2K26 · prototype on a local test chain</div>
        <h1>
          Lending you can <span className="grad">verify</span>,<br />not just trust.
        </h1>
        <p>
          TrustLend AI links identity, explainable AI risk, GenAI document verification, smart-contract escrow and
          IPFS evidence into one auditable loan lifecycle. Every decision leaves a hash you can check.
        </p>
        <div className="tech-strip">
          {TECH.map((t, i) => (
            <div className="tech" key={t.label} style={{ animationDelay: i * 80 + "ms" }}>
              {t.icon}
              <div><b>{t.label}</b><small>{t.note}</small></div>
            </div>
          ))}
        </div>
        <div className={"api-state " + (health?.ok ? "up" : health ? "down" : "")}>
          {health == null ? "Checking API…" : health.ok ? `API online · database ${health.db} · ML ${health.ml}` : "API unreachable — start the backend (uvicorn backend.main:app)"}
        </div>
      </header>

      <section className="personas">
        <h2><Lock size={18} /> Sign in to your portal</h2>
        {returning && <p className="role-note">Sign in and you'll go straight back to the page you were on.</p>}
        <p className="muted">Each role has its own portal. An account can only sign in through the portal for its role, and the server checks the role again on every request.</p>
        <div className="portal-grid">
          {PORTAL_DEFS.map((p, i) => (
            <a key={p.key} href={"#/login/" + p.key} className={"portal-card r-" + p.role} style={{ animationDelay: i * 90 + "ms" }}>
              <span className={"portal-icon r-" + p.role}>{p.icon(24)}</span>
              <div className="portal-body">
                <b>{p.name}</b>
                <small>{p.tagline}</small>
                <ul>{p.can.slice(0, 3).map((c) => <li key={c}>{c}</li>)}</ul>
              </div>
              <span className="portal-go">Sign in <ArrowRight size={16} /></span>
            </a>
          ))}
        </div>
      </section>
      <footer className="login-foot">
        Hackathon prototype. Synthetic data only, simulated money on a local Hardhat chain, demo accounts. Not a real credit decision system.
      </footer>
    </div>
  );
}
