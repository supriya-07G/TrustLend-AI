import {ArrowRight,Lock} from "lucide-react";
import {PORTAL_DEFS} from "./portalDefs";
import Artwork from "../../Artwork";

export default function Portals({ health, returning }: { health: any; returning?: boolean }) {
  return (
    <div className="login">
      <header className="login-hero">
        <div className="cover">
          <div className="pitch">
            <div className="brand"><img src={new URL("../../trustlend.svg", import.meta.url).href} width="36" height="36" alt=""/>TrustLend AI</div>
            <h1>Lending with <span className="grad">clarity.</span></h1>
            <p>Follow a loan from the first request to the final payment.</p>
          </div>
          <Artwork role="welcome"/>
        </div>
        <div className={"api-state " + (health?.ok ? "up" : health ? "down" : "")}>
          {health == null ? "Checking API…" : health.ok ? `API online · database ${health.db} · ML ${health.ml}` : "Sign-in service unavailable. Check the API connection."}
        </div>
      </header>

      <section className="personas">
        <h2><Lock size={18} /> Choose your portal</h2>
        {returning && <p className="role-note">Sign in and you'll go straight back to the page you were on.</p>}
        <p className="muted">Sign in or register for the role you need. Staff accounts require approval.</p>
        <div className="portal-grid">
          {PORTAL_DEFS.map((p, i) => (
            <div key={p.key} className={"portal-card r-" + p.role} style={{ animationDelay: i * 90 + "ms" }}>
              <span className={"portal-icon r-" + p.role}>{p.icon(24)}</span>
              <div className="portal-body">
                <b>{p.name}</b>
                <small>{p.tagline}</small>
                <ul>{p.can.slice(0, 3).map((c) => <li key={c}>{c}</li>)}</ul>
              </div>
              <div className="portal-go">
                <a href={"#/login/"+p.key} aria-label={"Sign in as "+p.role}>Sign in <ArrowRight size={16}/></a>
                <a href={"#/register/"+p.key} aria-label={"Register as "+p.role}>Register</a>
              </div>
            </div>
          ))}
        </div>
      </section>
      <footer className="login-foot">
        Hackathon prototype. Synthetic data only, simulated money on a local Hardhat chain, demo accounts. Not a real credit decision system.
      </footer>
    </div>
  );
}
