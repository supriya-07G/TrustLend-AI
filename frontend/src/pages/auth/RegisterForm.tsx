import { FormEvent, useState } from "react";
import { Building2, Check, Eye, EyeOff, Loader2, Lock, Mail, MapPin, ShieldAlert, User, UserPlus, X } from "lucide-react";
import { OtpChallenge, register } from "../../api";

/** Same rules as the server (backend/auth/accounts.py password_problems). */
export function passwordChecks(pw: string, email: string, name: string) {
  const low = pw.toLowerCase();
  const local = email.split("@")[0].toLowerCase();
  const personal = (local.length >= 4 && low.includes(local)) || name.split(/\s+/).some((p) => p.length >= 5 && low.includes(p.toLowerCase()));
  return [
    { label: "At least 12 characters", ok: pw.length >= 12 },
    { label: "Upper and lower case letters", ok: /[a-z]/.test(pw) && /[A-Z]/.test(pw) },
    { label: "A number", ok: /\d/.test(pw) },
    { label: "A symbol", ok: /[^A-Za-z0-9]/.test(pw) },
    { label: "Not your name or email", ok: pw.length > 0 && !personal },
  ];
}

export default function RegisterForm({ onChallenge }: { onChallenge: (ch: OtpChallenge) => void }) {
  const [f, setF] = useState({ name: "", business_name: "", city: "", email: "", password: "", confirm: "" });
  const [show, setShow] = useState(false);
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (k: keyof typeof f) => (e: any) => setF((x) => ({ ...x, [k]: e.target.value }));

  const checks = passwordChecks(f.password, f.email, f.name);
  const strong = checks.every((c) => c.ok);
  const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.email.trim());
  const errs: Record<string, string> = {};
  if (f.name.trim().length < 2) errs.name = "Enter your full name.";
  if (f.business_name.trim().length < 2) errs.business_name = "Enter your business name.";
  if (!emailOk) errs.email = "Enter a valid email address.";
  if (!strong) errs.password = "Password doesn't meet all the rules yet.";
  if (f.confirm !== f.password) errs.confirm = "Passwords don't match.";
  const score = checks.filter((c) => c.ok).length;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (Object.keys(errs).length || busy) return;
    setBusy(true); setError("");
    try {
      const ch = await register({ name: f.name.trim(), business_name: f.business_name.trim(), city: f.city.trim() || undefined,
                                  email: f.email.trim().toLowerCase(), password: f.password });
      setF((x) => ({ ...x, password: "", confirm: "" }));
      onChallenge(ch);
    } catch (err: any) {
      setError(err.message || "Could not create the account");
    } finally { setBusy(false); }
  }

  const field = (k: keyof typeof f, label: string, icon: any, props: any = {}) => (
    <label className={"field" + (touched && errs[k] ? " has-error" : "")}>
      {label}
      <span className="input-icon">{icon}<input value={f[k]} onChange={set(k)} disabled={busy} {...props} /></span>
      {touched && errs[k] && <small className="error-text">{errs[k]}</small>}
    </label>
  );

  return (
    <>
      <h2><UserPlus size={18} /> Create a borrower account</h2>
      <p className="muted">For businesses applying for credit. We'll email you a code to confirm the address.</p>
      <form onSubmit={submit} noValidate>
        <div className="reg-grid">
          {field("name", "Full name", <User size={16} />, { autoComplete: "name", maxLength: 80, placeholder: "e.g. Kavya Nair" })}
          {field("business_name", "Business name", <Building2 size={16} />, { autoComplete: "organization", maxLength: 120, placeholder: "e.g. Nair Organic Exports" })}
        </div>
        {field("city", "City (optional)", <MapPin size={16} />, { maxLength: 60, placeholder: "e.g. Thrissur, KL" })}
        {field("email", "Work email", <Mail size={16} />, { type: "email", autoComplete: "email", placeholder: "you@yourbusiness.in" })}
        <label className={"field" + (touched && errs.password ? " has-error" : "")}>
          Password
          <span className="input-icon">
            <Lock size={16} />
            <input type={show ? "text" : "password"} autoComplete="new-password" value={f.password} onChange={set("password")} disabled={busy} maxLength={128} />
            <button type="button" className="icon-btn reveal" onClick={() => setShow((v) => !v)} aria-label={show ? "Hide password" : "Show password"}>
              {show ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </span>
          <div className={"pw-meter s" + score}><span style={{ width: `${score * 20}%` }} /></div>
          <ul className="pw-rules">
            {checks.map((c) => <li key={c.label} className={c.ok ? "ok" : ""}>{c.ok ? <Check size={12} /> : <X size={12} />} {c.label}</li>)}
          </ul>
          {touched && errs.password && <small className="error-text">{errs.password}</small>}
        </label>
        {field("confirm", "Confirm password", <Lock size={16} />, { type: show ? "text" : "password", autoComplete: "new-password", maxLength: 128 })}

        {error && <div className="auth-error" role="alert"><ShieldAlert size={16} /><div>{error}</div></div>}
        <button className="btn full" type="submit" disabled={busy}>
          {busy ? <Loader2 className="spin" size={16} /> : <UserPlus size={16} />}
          <span>{busy ? "Creating…" : "Create account and email me a code"}</span>
        </button>
        <p className="muted small">New accounts are borrower accounts with the platform's default borrowing limit. Your lender can review it.</p>
      </form>
    </>
  );
}
