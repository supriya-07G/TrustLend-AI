import { FormEvent, useEffect, useRef, useState } from "react";
import {
  ArrowLeft, ArrowRight, Eye, EyeOff, Loader2, Lock, Mail, ShieldCheck, ShieldAlert, Check, X, KeyRound, Timer, MailCheck,
} from "lucide-react";
import { ApiError, LoginResult, OtpChallenge, PortalsResponse, api, getPortals, login, registerVerify, verifyOtp } from "../../api";
import OtpStep from "./OtpStep";
import RegisterForm from "./RegisterForm";
import { PORTAL_DEFS, PortalDef, portalFor } from "./portalDefs";

const STEPS = ["Checking password (PBKDF2-SHA256)", "Checking account matches this portal", "Emailing a one-time code"];

export default function PortalLogin({ portal, onSignedIn }: { portal: PortalDef; onSignedIn: (r: LoginResult, newAccount?: boolean) => void }) {
  const [info, setInfo] = useState<PortalsResponse | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState(-1);
  const [error, setError] = useState<{ text: string; portal?: string; locked?: number } | null>(null);
  const [touched, setTouched] = useState(false);
  const [shake, setShake] = useState(0);
  const [challenge, setChallenge] = useState<OtpChallenge | null>(null);
  const [mode, setMode] = useState<"signin" | "register">(() => (location.hash.endsWith("?register") ? "register" : "signin"));
  const emailRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    getPortals().then(setInfo).catch(() => setInfo(null));
    setEmail(""); setPassword(""); setError(null); setTouched(false); setStep(-1); setChallenge(null);
    setMode(portal.role === "borrower" && location.hash.endsWith("?register") ? "register" : "signin");
    emailRef.current?.focus();
  }, [portal.key]);

  // Count the lockout down so the user sees when they can try again.
  useEffect(() => {
    if (!error?.locked) return;
    const id = setInterval(() => setError((e) => (e?.locked ? { ...e, locked: e.locked - 1 } : e)), 1000);
    return () => clearInterval(id);
  }, [!!error?.locked]);

  const accounts = info?.portals.find((p) => p.key === portal.key)?.accounts || [];
  const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());
  const canSubmit = emailOk && password.length > 0 && !busy && !(error?.locked && error.locked > 0);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (!canSubmit) return;
    setBusy(true); setError(null); setStep(0);
    try {
      const res = await login(email.trim(), password, portal.key);
      setStep(1);
      await new Promise((r) => setTimeout(r, 300));
      setStep(2);
      await new Promise((r) => setTimeout(r, 300));
      setStep(3);
      await new Promise((r) => setTimeout(r, 250));
      setPassword("");
      setChallenge(res);
      setBusy(false);
    } catch (err: any) {
      const body = err instanceof ApiError ? err.body?.detail : null;
      if (err instanceof ApiError && err.status === 403 && body?.correct_portal)
        setError({ text: body.message, portal: body.correct_portal });
      else if (err instanceof ApiError && err.status === 429)
        setError({ text: err.message, locked: Number(String(err.message).match(/(\d+)\s*(more\s*)?seconds/)?.[1] || 60) });
      else setError({ text: err.message || "Sign-in failed" });
      setShake((n) => n + 1);
      setStep(-1);
      setBusy(false);
    }
  }

  function fill(a: { email: string }) {
    setEmail(a.email);
    if (info?.demo_password_hint) setPassword(info.demo_password_hint);
    setError(null);
  }

  const right = portalFor(error?.portal);
  const canRegister = portal.role === "borrower" && info?.registration_open !== false;
  const registering = challenge?.purpose === "register";
  const ttlMin = Math.round((info?.session_ttl_seconds || 3600) / 60);

  return (
    <div className={"auth-page r-" + portal.role}>
      <a className="link back" href="#/"><ArrowLeft size={15} /> All portals</a>
      <div className="auth-layout">
        <section className="auth-side">
          <span className={"portal-icon big r-" + portal.role}>{portal.icon(30)}</span>
          <div className="eyebrow">TrustLend AI · {portal.role} access</div>
          <h1>{portal.name}</h1>
          <p className="muted">{portal.tagline}</p>
          <h4>In this portal you can</h4>
          <ul className="cap-list ok">{portal.can.map((c) => <li key={c}><Check size={14} /> {c}</li>)}</ul>
          <h4>Blocked by the server</h4>
          <ul className="cap-list no">{portal.cannot.map((c) => <li key={c}><X size={14} /> {c}</li>)}</ul>
          <div className="sec-notes">
            <div><Lock size={14} /> Passwords are checked against salted PBKDF2 hashes, never stored in plain text.</div>
            <div><ShieldAlert size={14} /> {info?.max_failed_attempts ?? 5} wrong attempts lock the account for {Math.round((info?.lockout_seconds ?? 300) / 60)} minutes.</div>
            <div><MailCheck size={14} /> Two-step sign-in: after the password, a single-use 6-digit code is emailed to you ({Math.round((info?.second_factor?.code_ttl_seconds ?? 180) / 60)} min, {info?.second_factor?.max_attempts ?? 5} tries).</div>
            <div><Timer size={14} /> Sessions are Ed25519-signed, expire after {ttlMin} minutes and are revoked on sign-out.</div>
          </div>
        </section>

        <section className="auth-card" key={shake} data-shake={shake > 0 || undefined}>
          <ol className="auth-progress">
            <li className={challenge ? "done" : "on"}><span>1</span> {mode === "register" ? "Your details" : "Password"}</li>
            <li className={challenge ? "on" : ""}><span>2</span> Email code</li>
            <li><span>3</span> Signed session</li>
          </ol>
          {challenge ? (
            <OtpStep challenge={challenge}
              intro={registering
                ? <>Almost done, <b className="hl">{challenge.user.name}</b>. Enter the code we emailed to verify your address and create your account.</>
                : <>Password accepted for <b className="hl">{challenge.user.name}</b>. Enter the code to finish signing in.</>}
              actionLabel={registering ? "Verify and create account" : undefined}
              doneLabel={registering ? "Account created · opening your portal" : undefined}
              backLabel={registering ? "Change my details" : undefined}
              verify={async (cid, code) => {
                const res = registering ? await registerVerify(cid, code) : await verifyOtp(cid, code);
                const s = await api("/auth/session", { asToken: res.token });
                if (s.role !== portal.role) throw new Error("Server returned a different role than this portal.");
                setTimeout(() => onSignedIn(res, registering), 650);
              }}
              onRestart={(msg) => { setChallenge(null); setStep(-1); if (msg) { setError({ text: msg }); setShake((n) => n + 1); } }} />
          ) : (<>
          {canRegister && (
            <div className="auth-tabs" role="tablist">
              <button type="button" role="tab" aria-selected={mode === "signin"} className={mode === "signin" ? "on" : ""} onClick={() => { setMode("signin"); setError(null); }}>Sign in</button>
              <button type="button" role="tab" aria-selected={mode === "register"} className={mode === "register" ? "on" : ""} onClick={() => { setMode("register"); setError(null); }}>Create account</button>
            </div>
          )}
          {mode === "register" && canRegister ? <RegisterForm onChallenge={setChallenge} /> : (<>
          <h2><KeyRound size={18} /> Sign in</h2>
          <p className="muted">New here? <a href={"#/register/" + portal.key}>Register as {portal.role}</a></p>
          <form onSubmit={submit} noValidate>
            <label className={"field" + (touched && !emailOk ? " has-error" : "")}>
              Email
              <span className="input-icon">
                <Mail size={16} />
                <input ref={emailRef} type="email" autoComplete="username" value={email} disabled={busy}
                  placeholder={accounts[0]?.email || "you@example.com"} onChange={(e) => setEmail(e.target.value)} />
              </span>
              {touched && !emailOk && <small className="error-text">Enter a valid email address.</small>}
            </label>
            <label className={"field" + (touched && !password ? " has-error" : "")}>
              Password
              <span className="input-icon">
                <Lock size={16} />
                <input type={show ? "text" : "password"} autoComplete="current-password" value={password} disabled={busy}
                  placeholder="••••••••" onChange={(e) => setPassword(e.target.value)} />
                <button type="button" className="icon-btn reveal" onClick={() => setShow((v) => !v)}
                  aria-label={show ? "Hide password" : "Show password"}>{show ? <EyeOff size={16} /> : <Eye size={16} />}</button>
              </span>
              {touched && !password && <small className="error-text">Enter your password.</small>}
            </label>

            {error && (
              <div className="auth-error" role="alert">
                <ShieldAlert size={16} />
                <div>
                  {error.locked && error.locked > 0 ? `Too many failed attempts. Try again in ${error.locked}s.` : error.locked !== undefined ? "Lock expired. You can try again." : error.text}
                  {right && <a className="link" href={"#/login/" + right.key}>Go to the {right.name.toLowerCase()} <ArrowRight size={14} /></a>}
                </div>
              </div>
            )}

            <button className="btn full" type="submit" disabled={busy || !!(error?.locked && error.locked > 0)}>
              {busy ? <Loader2 className="spin" size={16} /> : <ShieldCheck size={16} />}
              <span>{busy ? "Checking…" : "Continue"}</span>
            </button>
          </form>

          {step >= 0 && (
            <ol className="issue-steps auth-steps">
              {STEPS.map((s, i) => (
                <li key={s} className={step > i ? "on" : step === i ? "now" : ""}>
                  {step > i ? <Check size={13} /> : step === i ? <Loader2 size={13} className="spin" /> : <span className="dot" />} {s}
                </li>
              ))}
            </ol>
          )}

          {accounts.length > 0 && (
            <div className="demo-accounts">
              <h4>Demo accounts for this portal</h4>
              {accounts.map((a) => (
                <button type="button" key={a.email} className="demo-acc" onClick={() => fill(a)} disabled={busy}>
                  <span className={"avatar sm r-" + portal.role}>{a.name.split(" ").map((x) => x[0]).join("").slice(0, 2).toUpperCase()}</span>
                  <span><b>{a.name}</b><small>{a.title} · <code>{a.email}</code></small></span>
                </button>
              ))}
              {info?.demo_password_hint && (
                <p className="muted small">Synthetic accounts. Demo password: <code>{info.demo_password_hint}</code>. Click an account to fill the form.</p>
              )}
            </div>
          )}
          {portal.role !== "borrower" && <p className="muted small">New {portal.role}? <a href={"#/register/" + portal.key}>Request access</a>. A platform operator approves staff roles before you can sign in.</p>}
          {canRegister && <p className="muted small">New here? <a href="#" onClick={(e) => { e.preventDefault(); setMode("register"); }}>Create a borrower account</a>.</p>}
          </>)}
          <p className="muted small switch-portal">
            Not a {portal.role}?{" "}
            {PORTAL_DEFS.filter((p) => p.key !== portal.key).map((p, i, arr) => (
              <span key={p.key}><a href={"#/login/" + p.key}>{p.name}</a>{i < arr.length - 1 ? " · " : ""}</span>
            ))}
          </p>
          </>)}
        </section>
      </div>
    </div>
  );
}
