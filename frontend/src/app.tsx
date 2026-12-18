import { createContext, useContext, useEffect, useState } from "react";
import {
  LayoutDashboard, FilePlus2, ShieldCheck, Brain, Settings2, LogOut, Link2, Lock, Activity,
} from "lucide-react";
import { PERSONAS, Persona, api, setToken, setUnauthorizedHandler } from "./api";
import { ChainBackdrop } from "./fx";
import { useToast } from "./ui";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Apply from "./pages/Apply";
import LoanDetail from "./pages/LoanDetail";
import Admin from "./pages/Admin";
import ModelLab from "./pages/ModelLab";
import Security from "./pages/Security";

export interface Session {
  persona: Persona;
  token: string;
  identity: any;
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
  const [session, setSession] = useState<Session | null>(() => {
    try {
      const s = JSON.parse(sessionStorage.getItem(STORE) || "null");
      if (s?.token) {
        setToken(s.token);
        return { ...s, persona: PERSONAS.find((p) => p.key === s.persona.key) || s.persona };
      }
    } catch {}
    return null;
  });
  const [health, setHealth] = useState<any>(null);
  const toast = useToast();
  const route = useRoute();

  function logout(reason?: string) {
    try { sessionStorage.removeItem(STORE); } catch {}
    setToken("");
    setSession(null);
    // Switching persona mid-demo keeps you on the same loan so the next actor can act on it.
    const here = location.hash.slice(1);
    try { if (!reason && here.startsWith("/loan/")) sessionStorage.setItem("trustlend.return", here); } catch {}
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

  function onSignedIn(s: Session) {
    setToken(s.token);
    try { sessionStorage.setItem(STORE, JSON.stringify(s)); } catch {}
    setSession(s);
    let back = "/";
    try { back = sessionStorage.getItem("trustlend.return") || "/"; sessionStorage.removeItem("trustlend.return"); } catch {}
    navigate(back);
  }

  if (!session)
    return (
      <>
        <ChainBackdrop intensity={1.2} />
        <Login onSignedIn={onSignedIn} health={health} />
      </>
    );

  const role = session.persona.role;
  const nav = [
    { to: "/", label: "Dashboard", icon: <LayoutDashboard size={18} />, show: true },
    { to: "/apply", label: "New application", icon: <FilePlus2 size={18} />, show: role === "borrower" },
    { to: "/models", label: "AI model lab", icon: <Brain size={18} />, show: role !== "borrower" },
    { to: "/admin", label: "Administration", icon: <Settings2 size={18} />, show: role === "admin" || role === "auditor" },
    { to: "/security", label: "Access control tests", icon: <Lock size={18} />, show: true },
  ].filter((n) => n.show);

  let page;
  if (route.startsWith("/loan/")) page = <LoanDetail loanId={route.slice(6)} />;
  else if (route === "/apply" && role === "borrower") page = <Apply />;
  else if (route === "/admin" && (role === "admin" || role === "auditor")) page = <Admin />;
  else if (route === "/models" && role !== "borrower") page = <ModelLab />;
  else if (route === "/security") page = <Security />;
  else page = <Dashboard />;

  return (
    <SessionCtx.Provider value={{ session, logout: () => logout() }}>
      <ChainBackdrop intensity={0.55} />
      <div className="shell">
        <aside className="sidebar">
          <a className="brand" href="#/">
            <span className="brand-mark"><Link2 size={20} /></span>
            <span>TrustLend<b>AI</b></span>
          </a>
          <nav>
            {nav.map((n) => (
              <a key={n.to} href={"#" + n.to}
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
                <small className="verified"><ShieldCheck size={12} /> {session.identity?.user_id}{session.identity?.institution_id ? " · " + session.identity.institution_id : ""}</small>
              </div>
            </div>
            <button className="btn ghost sm full" onClick={() => logout()}>
              <LogOut size={15} /> <span>Switch persona</span>
            </button>
          </div>
        </aside>
        <main className="main" key={route}>{page}</main>
      </div>
    </SessionCtx.Provider>
  );
}
