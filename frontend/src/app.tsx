import Register from "./pages/auth/Register";
import { ReactElement, createContext, useContext, useEffect, useState } from "react";
import {
  LayoutDashboard, FilePlus2, ShieldCheck, Brain, Settings2, LogOut, Link2, PanelLeft, Lock, Activity, Timer, ShieldAlert, ArrowLeft, LockKeyholeOpen, Gauge,
} from "lucide-react";
import { PERSONAS, Persona, LoginResult, api, setToken, setUnauthorizedHandler, logoutSession } from "./api";
import { ChainBackdrop } from "./fx";
import { useToast } from "./ui";
import Portals from "./pages/auth/Portals";
import PortalLogin from "./pages/auth/PortalLogin";
import StepUpModal from "./pages/auth/StepUpModal";
import TransferApprovalModal from "./pages/auth/TransferApprovalModal";
import { portalFor, portalForRole } from "./pages/auth/portalDefs";
import Dashboard from "./pages/Dashboard";
import Apply from "./pages/Apply";
import LoanDetail from "./pages/LoanDetail";
import Admin from "./pages/Admin";
import ModelLab from "./pages/ModelLab";
import Security from "./pages/Security";
import Limits from "./pages/Limits";

export interface Session {
  persona: Persona;
  token: string;
  identity: any;
  /** Unix seconds when the signed credential stops being accepted. */
  expiresAt: number;
  email: string;
  sessionId: string;
}
const SessionCtx = createContext<{ session: Session; logout: () => void } | null>(null);
export const useSession = () => useContext(SessionCtx)!;

export function navigate(to: string) {
  location.hash = to;
}
function useRoute() {
  const [route, setRoute] = useState(location.hash.slice(1) || "/");
  useEffect(() => {
    const on = () => {
      setRoute(location.hash.slice(1) || "/");
      window.scrollTo({ top: 0, behavior: "smooth" });
    };
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  return route;
}

const STORE = "trustlend.session";

export default function App() {
  const [compact, setCompact] = useState(() => window.matchMedia("(max-width:820px)").matches);
  const [checking, setChecking] = useState(true);
  const [session, setSession] = useState<Session | null>(() => {
    try {
      const s = JSON.parse(sessionStorage.getItem(STORE) || "null");
      if (s?.token && s.expiresAt * 1000 > Date.now()) {
        setToken(s.token);
        // Re-attach the preset's non-serialisable parts, but keep this user's own name and title.
        const preset = PERSONAS.find((p) => p.key === s.persona.key);
        const { name, title, role, auth, token } = s.persona;
        return { ...s, persona: preset ? { ...preset, name, title, role, auth, token } : s.persona };
      }
    } catch {}
    return null;
  });
  const [health, setHealth] = useState<any>(null);
  const toast = useToast();
  const route = useRoute();

  function logout(reason?: string) {
    try {
      const old = JSON.parse(sessionStorage.getItem(STORE) || "null");
      if (old?.token && !reason) logoutSession(old.token);
      sessionStorage.removeItem(STORE);
    } catch {}
    setToken("");
    setSession(null);
    // Switching persona mid-demo keeps you on the same loan so the next actor can act on it.
    const here = location.hash.slice(1);
    try { if (here.startsWith("/loan/") || (reason && here !== "/")) sessionStorage.setItem("trustlend.return", here); } catch {}
    navigate("/");
    if (reason) toast({ kind: "err", title: "Session ended", body: reason });
  }
  useEffect(() => {
    setUnauthorizedHandler(() => logout("Your signed credential expired or the API restarted. Sign in again."));
    const poll = () =>
      Promise.all([api("/ready"), api("/ml/health")])
        .then(([r, m]) => setHealth({ ok: true, db: r.database, ml: m.overall_status }))
        .catch(() => setHealth({ ok: false }));
    poll();
    const id = setInterval(poll, 15000);
    return () => clearInterval(id);
  }, []);

  function onSignedIn(r: LoginResult, newAccount = false) {
    const base = PERSONAS.find((p) => p.key === r.user.persona_key) || PERSONAS.find((p) => p.role === r.user.role)!;
    const s: Session = {
      persona: { ...base, name: r.user.name, title: r.user.title, role: r.user.role, auth: "signed", token: undefined },
      token: r.token,
      identity: { user_id: r.user.user_id, role: r.user.role, institution_id: r.user.institution_id, permissions: r.user.permissions },
      expiresAt: r.expires_at,
      email: r.user.email,
      sessionId: r.session_id,
    };
    setToken(s.token);
    try { sessionStorage.setItem(STORE, JSON.stringify(s)); } catch {}
    setSession(s);
    let back = "/";
    try { back = (!newAccount && sessionStorage.getItem("trustlend.return")) || "/"; sessionStorage.removeItem("trustlend.return"); } catch {}
    navigate(back);
  }

  // Validate a restored session against the server once (it may have been revoked or the API restarted).
  useEffect(() => {
    if (!session) { setChecking(false); return; }
    let cancelled = false;
    api("/auth/session").then((verified) => {
      if (cancelled) return;
      if (!verified.authenticated || verified.role !== session.persona.role ||
          verified.user_id !== session.identity.user_id || verified.session_id !== session.sessionId ||
          !verified.auth_methods?.includes("otp")) logout("Please sign in again.");
    }).catch(() => {
      if (!cancelled) logout("Could not verify your session. Sign in again.");
    }).finally(() => { if (!cancelled) setChecking(false); });
    return () => { cancelled = true; };
  }, []);

  // Step-up window for money actions (server is the source of truth; this is only the indicator).
  const [stepUpUntil, setStepUpUntil] = useState(0);
  useEffect(() => { setStepUpUntil(0); }, [session?.token]);

  // Expire the session client-side at the same moment the server stops accepting it.
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!session) return;
    const id = setInterval(() => {
      setNow(Date.now());
      if (session.expiresAt * 1000 <= Date.now()) logout("Your session expired. Sign in again to continue.");
    }, 1000);
    return () => clearInterval(id);
  }, [session?.token]);

  if (checking) return <p role="status">Checking session…</p>;
  if (!session) {
    const registration = portalFor(route.match(/^\/register\/(\w+)$/)?.[1]);
    if (registration) return <Register key={registration.key} portal={registration}/>;
    const login = route.match(/^\/login\/(\w+)(?:\?register)?$/);
    const portal = portalFor(login?.[1]);
    // Any protected route while signed out: remember it and send the user to the portals.
    if (!portal && route !== "/" && !route.startsWith("/login")) {
      try { sessionStorage.setItem("trustlend.return", route); } catch {}
      navigate("/");
    }
    let returning = false;
    try { returning = !!sessionStorage.getItem("trustlend.return"); } catch {}
    return (
      <>
        <ChainBackdrop intensity={portal ? 0.8 : 1.2} />
        {portal ? <PortalLogin portal={portal} onSignedIn={onSignedIn} /> : <Portals health={health} returning={returning} />}
      </>
    );
  }
  if (route.startsWith("/login") || route.startsWith("/register")) navigate("/");

  const role = session.persona.role;
  const nav = [
    { to: "/", label: "Dashboard", icon: <LayoutDashboard size={18} />, show: true },
    { to: "/apply", label: "New application", icon: <FilePlus2 size={18} />, show: role === "borrower" },
    { to: "/limits", label: "Borrower limits", icon: <Gauge size={18} />, show: role !== "borrower" },
    { to: "/models", label: "AI model lab", icon: <Brain size={18} />, show: role !== "borrower" },
    { to: "/admin", label: "Administration", icon: <Settings2 size={18} />, show: role === "admin" || role === "auditor" },
    { to: "/security", label: "Access control tests", icon: <Lock size={18} />, show: true },
  ].filter((n) => n.show);

  // Route guard: each page declares the roles allowed to open it; anything else gets a clear 403.
  const ROUTES: Record<string, { roles: string[]; el: () => ReactElement; label: string }> = {
    "/apply": { roles: ["borrower"], el: () => <Apply />, label: "New application" },
    "/admin": { roles: ["admin", "auditor"], el: () => <Admin />, label: "Administration" },
    "/limits": { roles: ["lender", "auditor", "admin"], el: () => <Limits />, label: "Borrower limits" },
    "/models": { roles: ["lender", "auditor", "admin"], el: () => <ModelLab />, label: "AI model lab" },
    "/security": { roles: ["borrower", "lender", "auditor", "admin"], el: () => <Security />, label: "Access control tests" },
  };
  let page;
  const guarded = ROUTES[route];
  if (route.startsWith("/loan/")) page = <LoanDetail loanId={route.slice(6)} />;
  else if (guarded) page = guarded.roles.includes(role) ? guarded.el() : <Forbidden what={guarded.label} roles={guarded.roles} role={role} />;
  else page = <Dashboard />;

  const left = Math.max(0, Math.floor(session.expiresAt - now / 1000));
  const moneyLeft = Math.max(0, Math.floor((stepUpUntil - now) / 1000));
  const portal = portalForRole(role);

  return (
    <SessionCtx.Provider value={{ session, logout: () => logout() }}>
      <ChainBackdrop intensity={0.55} />
      <StepUpModal onGranted={(sec) => setStepUpUntil(Date.now() + sec * 1000)} />
      <TransferApprovalModal />
      <div className={compact ? "shell compact" : "shell"}>
        <aside className="sidebar">
          <button className="rail-toggle" aria-label={compact ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!compact} aria-controls="workspace-nav" onClick={()=>setCompact(!compact)}><PanelLeft size={20}/></button>
          <a className="brand" href="#/">
            <img src={new URL("./trustlend.svg", import.meta.url).href} width="36" height="36" alt=""/>
            <span>TrustLend<b>AI</b></span>
          </a>
          <nav id="workspace-nav">
            {nav.map((n) => (
              <a title={n.label} aria-label={n.label} key={n.to} href={"#" + n.to}
                className={(n.to === "/" ? route === "/" || route.startsWith("/loan/") : route === n.to) ? "active" : ""}>
                {n.icon}
                <span>{n.label}</span>
              </a>
            ))}
          </nav>
          <div className="side-foot">
            <div className={"health " + (health?.ok ? "up" : "down")}>
              <Activity size={14} />
              <span>
                {health?.ok ? `API online · DB ${health.db?.toLowerCase()} · ML ${health.ml === "READY" ? "ready" : "partial"}` : "API unreachable"}
              </span>
            </div>
            <div className="who">
              <span className={"avatar r-" + role}>{session.persona.name.split(" ").map((x) => x[0]).join("").slice(0, 2).toUpperCase()}</span>
              <div>
                <b>{session.persona.name}</b>
                <small>{session.persona.title}</small>
                <small className="who-email">{session.email}</small>
                <small className="verified"><ShieldCheck size={12} /> {session.identity?.user_id}{session.identity?.institution_id ? " · " + session.identity.institution_id : ""}</small>
              </div>
            </div>
            {moneyLeft > 0 && (
              <div className="session-timer money" title="Money actions confirmed by email code">
                <LockKeyholeOpen size={13} /> Money actions unlocked · {Math.floor(moneyLeft / 60)}:{String(moneyLeft % 60).padStart(2, "0")}
              </div>
            )}
            <div className={"session-timer" + (left < 300 ? " soon" : "")} title={"Session " + session.sessionId}>
              <Timer size={13} /> {portal.name} · expires in {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
            </div>
            <button aria-label="Sign out" title="Sign out" className="btn ghost sm full" onClick={() => logout()}>
              <LogOut size={15} /> <span>Sign out</span>
            </button>
          </div>
        </aside>
        <main className="main" key={route}>{page}</main>
      </div>
    </SessionCtx.Provider>
  );
}

function Forbidden({ what, roles, role }: { what: string; roles: string[]; role: string }) {
  return (
    <div className="forbidden">
      <span className="forbidden-icon"><ShieldAlert size={34} /></span>
      <div className="eyebrow">403 · access denied</div>
      <h1>{what} is not available to {role} accounts</h1>
      <p className="muted">
        This page is limited to: {roles.join(", ")}. The same rule is enforced by the API on every request, so hiding the
        menu item is not the only protection.
      </p>
      <a className="btn ghost" href="#/"><ArrowLeft size={15} /> Back to dashboard</a>
    </div>
  );
}
