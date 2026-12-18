import { useState } from "react";
import { Fingerprint, Blocks, FileSearch, Brain, Database, ScrollText, ShieldCheck, ArrowRight, Loader2, KeyRound } from "lucide-react";
import { PERSONAS, Persona, signIn } from "../api";
import { useToast } from "../ui";

const TECH = [
  { icon: <Fingerprint size={18} />, label: "Digital identity", note: "Ed25519 signed credentials + role checks" },
  { icon: <Blocks size={18} />, label: "Blockchain ledger", note: "Hardhat EVM + hash-linked audit trail" },
  { icon: <ScrollText size={18} />, label: "Smart contract", note: "Lending.sol enforces every stage" },
  { icon: <Brain size={18} />, label: "Explainable AI", note: "XGBoost borrower & lender risk models" },
  { icon: <FileSearch size={18} />, label: "GenAI verification", note: "Evidence-grounded document checks" },
  { icon: <Database size={18} />, label: "IPFS storage", note: "Helia UnixFS, content IDs + SHA-256" },
];

const GROUPS: { label: string; roles: string[] }[] = [
  { label: "Borrowers", roles: ["borrower"] },
  { label: "Lending institution", roles: ["lender"] },
  { label: "Oversight", roles: ["auditor", "admin"] },
];

export default function Login({ onSignedIn, health }: { onSignedIn: (s: any) => void; health: any }) {
  const [pending, setPending] = useState<string | null>(null);
  const [step, setStep] = useState(0);
  const toast = useToast();

  async function choose(p: Persona) {
    if (pending) return;
    setPending(p.key);
    setStep(1);
    try {
      const res = await signIn(p);
      setStep(2);
      if (res.identity.role !== p.role) throw new Error("Credential role does not match the persona.");
      await new Promise((r) => setTimeout(r, 650));
      setStep(3);
      await new Promise((r) => setTimeout(r, 450));
      onSignedIn({ persona: p, token: res.token, identity: res.identity });
    } catch (e: any) {
      toast({ kind: "err", title: "Sign-in failed", body: e.message });
      setPending(null);
      setStep(0);
    }
  }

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
        <h2><KeyRound size={18} /> Choose a demo identity</h2>
        <p className="muted">Synthetic personas only. Borrower, auditor and admin receive a freshly signed Ed25519 credential; lender officers use their institution's demo token so maker and checker are two different people.</p>
        {GROUPS.map((g) => (
          <div key={g.label} className="persona-group">
            <h4>{g.label}</h4>
            <div className="persona-grid">
              {PERSONAS.filter((p) => g.roles.includes(p.role)).map((p) => (
                <button key={p.key} className={"persona r-" + p.role + (pending === p.key ? " pending" : "")}
                  onClick={() => choose(p)} disabled={!!pending && pending !== p.key}>
                  <span className={"avatar r-" + p.role}>{p.name.split(" ").map((x) => x[0]).join("").slice(0, 2).toUpperCase()}</span>
                  <div>
                    <b>{p.name}</b>
                    <small>{p.title}</small>
                    <p>{p.blurb}</p>
                    <span className="auth-kind">{p.auth === "signed" ? "Ed25519 signed credential" : "Institution demo token"}</span>
                  </div>
                  {pending === p.key ? <Loader2 className="spin" /> : <ArrowRight className="go" />}
                  {pending === p.key && (
                    <ol className="issue-steps">
                      <li className={step >= 1 ? "on" : ""}>{p.auth === "signed" ? "Issuing signed credential" : "Presenting institution token"}</li>
                      <li className={step >= 2 ? "on" : ""}>Backend verifying signature & role</li>
                      <li className={step >= 3 ? "on" : ""}><ShieldCheck size={13} /> Identity bound to session</li>
                    </ol>
                  )}
                </button>
              ))}
            </div>
          </div>
        ))}
      </section>
      <footer className="login-foot">
        Hackathon prototype. Synthetic data only, simulated money on a local Hardhat chain, demo credentials. Not a real credit decision system.
      </footer>
    </div>
  );
}
