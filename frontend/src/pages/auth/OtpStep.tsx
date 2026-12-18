import React, { ClipboardEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { ArrowLeft, Check, Inbox, Loader2, MailCheck, RotateCw, ShieldAlert, ShieldCheck } from "lucide-react";
import { ApiError, OtpChallenge, demoInbox, resendOtp } from "../../api";

const LEN = 6;

export default function OtpStep({ challenge: first, verify, onRestart, title = "Check your email", intro, backLabel = "Use a different account", doneLabel = "Verified · opening your portal", actionLabel = "Verify and sign in" }: {
  challenge: OtpChallenge;
  /** Throw to reject the code; resolve when verified. */
  verify: (challengeId: string, code: string) => Promise<void>;
  onRestart: (msg?: string) => void;
  title?: string; intro?: React.ReactNode; backLabel?: string; doneLabel?: string; actionLabel?: string;
}) {
  const [ch, setCh] = useState(first);
  const [digits, setDigits] = useState<string[]>(Array(LEN).fill(""));
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shake, setShake] = useState(0);
  const [mail, setMail] = useState<Awaited<ReturnType<typeof demoInbox>> | null>(null);
  const [mailOpen, setMailOpen] = useState(false);
  const [t0, setT0] = useState(Date.now());
  const [now, setNow] = useState(Date.now());
  const boxes = useRef<(HTMLInputElement | null)[]>([]);

  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 500); return () => clearInterval(id); }, []);
  useEffect(() => { boxes.current[0]?.focus(); }, [ch.challenge_id, t0]);
  useEffect(() => {
    setMail(null);
    if (ch.delivery !== "demo-inbox") return;
    // Simulate the mail "arriving" a moment after sending.
    const id = setTimeout(() => demoInbox(ch.challenge_id).then(setMail).catch(() => {}), 900);
    return () => clearTimeout(id);
  }, [ch.challenge_id, t0]);

  const elapsed = (now - t0) / 1000;
  const expiresIn = Math.max(0, Math.round(ch.expires_in - elapsed));
  const resendIn = Math.max(0, Math.ceil(ch.resend_after - elapsed));
  const code = digits.join("");

  useEffect(() => { if (expiresIn === 0 && !done) setError("This code has expired. Send a new one."); }, [expiresIn === 0]);

  async function submit(value = code) {
    if (value.length !== LEN || busy || done) return;
    setBusy(true); setError(null);
    try {
      await verify(ch.challenge_id, value);
      setDone(true);
    } catch (e: any) {
      if (e instanceof ApiError && e.status === 410) return onRestart(e.message);
      setError(e.message);
      setShake((n) => n + 1);
      setDigits(Array(LEN).fill(""));
      setTimeout(() => boxes.current[0]?.focus(), 30);
      setBusy(false);
    }
  }

  function setAt(i: number, v: string) {
    const d = v.replace(/\D/g, "");
    if (!d) { const next = [...digits]; next[i] = ""; setDigits(next); return; }
    const next = [...digits];
    for (let k = 0; k < d.length && i + k < LEN; k++) next[i + k] = d[k];
    setDigits(next);
    const j = Math.min(LEN - 1, i + d.length);
    boxes.current[j]?.focus();
    if (next.every(Boolean)) submit(next.join(""));
  }
  function onKey(i: number, e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Backspace" && !digits[i] && i > 0) boxes.current[i - 1]?.focus();
    if (e.key === "ArrowLeft" && i > 0) boxes.current[i - 1]?.focus();
    if (e.key === "ArrowRight" && i < LEN - 1) boxes.current[i + 1]?.focus();
    if (e.key === "Enter") submit();
  }
  function onPaste(e: ClipboardEvent<HTMLInputElement>) {
    const d = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, LEN);
    if (d) { e.preventDefault(); setAt(0, d); }
  }

  async function resend() {
    setError(null);
    try {
      const next = await resendOtp(ch.challenge_id);
      setCh(next); setT0(Date.now()); setNow(Date.now()); setDigits(Array(LEN).fill(""));
    } catch (e: any) {
      if (e instanceof ApiError && e.status === 410) return onRestart(e.message);
      setError(e.message);
    }
  }

  const mm = `${Math.floor(expiresIn / 60)}:${String(expiresIn % 60).padStart(2, "0")}`;

  return (
    <div className="otp-step">
      <button className="link back" type="button" onClick={() => onRestart()}><ArrowLeft size={15} /> {backLabel}</button>
      <h2><MailCheck size={18} /> {title}</h2>
      <p className="muted">
        {intro ?? <>Password accepted for <b className="hl">{ch.user.name}</b>.</>} We sent a 6-digit code to <code>{ch.sent_to}</code>.
      </p>

      <div className={"otp-boxes" + (done ? " ok" : "")} key={shake} data-shake={shake > 0 || undefined}>
        {digits.map((d, i) => (
          <input key={i} ref={(el) => { boxes.current[i] = el; }} value={d} inputMode="numeric" autoComplete={i === 0 ? "one-time-code" : "off"}
            maxLength={LEN} aria-label={`Digit ${i + 1}`} disabled={busy || done || expiresIn === 0}
            onChange={(e) => setAt(i, e.target.value)} onKeyDown={(e) => onKey(i, e)} onPaste={onPaste}
            onFocus={(e) => e.target.select()} />
        ))}
      </div>

      <div className="otp-meta">
        <span className={expiresIn < 60 ? "warn-text" : ""}>{expiresIn > 0 ? `Code expires in ${mm}` : "Code expired"}</span>
        <button type="button" className="link" disabled={resendIn > 0 || ch.sends_left <= 0} onClick={resend}>
          <RotateCw size={13} /> {ch.sends_left <= 0 ? "No resends left" : resendIn > 0 ? `Resend in ${resendIn}s` : "Resend code"}
        </button>
      </div>

      {error && <div className="auth-error" role="alert"><ShieldAlert size={16} /><div>{error}</div></div>}

      <button className="btn full" type="button" onClick={() => submit()} disabled={code.length !== LEN || busy || done}>
        {done ? <Check size={16} /> : busy ? <Loader2 className="spin" size={16} /> : <ShieldCheck size={16} />}
        <span>{done ? doneLabel : busy ? "Verifying…" : actionLabel}</span>
      </button>

      {ch.delivery === "demo-inbox" && (
        <div className="demo-inbox">
          <div className="demo-inbox-head">
            <Inbox size={15} /> <b>Demo inbox</b>
            <small>Shown here because this is a demo or test address, or no email provider is set up. Real addresses get a real email once Resend, Brevo, SendGrid or SMTP is configured.</small>
          </div>
          {!mail ? (
            <div className="mail-row pending"><Loader2 size={14} className="spin" /> Delivering…</div>
          ) : (
            <>
              <button type="button" className="mail-row" onClick={() => setMailOpen((v) => !v)}>
                <span className="mail-dot" />
                <span className="mail-from">TrustLend AI</span>
                <span className="mail-subj">{mail.subject}</span>
                <span className="mail-to">to {mail.to}</span>
              </button>
              {mailOpen && <iframe className="mail-frame" title="Verification email" sandbox="" srcDoc={mail.html} />}
            </>
          )}
        </div>
      )}
    </div>
  );
}
