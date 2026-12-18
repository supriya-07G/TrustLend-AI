// Shared building blocks: toasts, cards, buttons with async state, hashes, form fields.
import { createContext, ReactNode, useCallback, useContext, useState } from "react";
import { Check, Copy, Loader2, X, Blocks, AlertTriangle, CircleCheck } from "lucide-react";
import { ApiError, short } from "./api";

type Toast = { id: number; kind: "ok" | "err" | "chain"; title: string; body?: string; tx?: string; block?: number };
const ToastCtx = createContext<(t: Omit<Toast, "id">) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((t: Omit<Toast, "id">) => {
    const id = Date.now() + Math.random();
    setItems((xs) => [...xs.slice(-3), { ...t, id }]);
    setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), t.kind === "err" ? 9000 : 6500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={"toast " + t.kind}>
            <div className="toast-icon">
              {t.kind === "ok" ? <CircleCheck /> : t.kind === "err" ? <AlertTriangle /> : <Blocks />}
              {t.kind === "chain" && <span className="block-drop" />}
            </div>
            <div className="toast-body">
              <b>{t.title}</b>
              {t.body && <p>{t.body}</p>}
              {t.tx && (
                <code>
                  tx {short(t.tx, 10)}
                  {t.block != null && <> · block #{t.block}</>}
                </code>
              )}
            </div>
            <button className="icon-btn" aria-label="Dismiss" onClick={() => setItems((xs) => xs.filter((x) => x.id !== t.id))}>
              <X size={14} />
            </button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export function Card({ title, icon, children, actions, className = "", sub }:
  { title?: ReactNode; icon?: ReactNode; children: ReactNode; actions?: ReactNode; className?: string; sub?: ReactNode }) {
  return (
    <section className={"card " + className}>
      {(title || actions) && (
        <header className="card-head">
          <div className="card-title">
            {icon && <span className="card-icon">{icon}</span>}
            <div>
              <h3>{title}</h3>
              {sub && <small>{sub}</small>}
            </div>
          </div>
          {actions && <div className="card-actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

/** Button that runs an async action, shows a spinner, and reports API errors as toasts. */
export function Btn({ onClick, children, variant = "primary", disabled, title, type = "button", small }:
  { onClick?: () => any; children: ReactNode; variant?: "primary" | "ghost" | "danger" | "ok" | "violet";
    disabled?: boolean; title?: string; type?: "button" | "submit"; small?: boolean }) {
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  async function run() {
    if (!onClick || busy) return;
    setBusy(true);
    try {
      await onClick();
    } catch (e: any) {
      toast({
        kind: "err",
        title: e instanceof ApiError && e.status ? `Rejected · HTTP ${e.status}` : "Action failed",
        body: e.message,
      });
    } finally {
      setBusy(false);
    }
  }
  return (
    <button type={type} className={`btn ${variant} ${small ? "sm" : ""} ${busy ? "busy" : ""}`}
      onClick={type === "submit" ? undefined : run} disabled={disabled || busy} title={title}>
      {busy && <Loader2 className="spin" size={16} />}
      <span>{children}</span>
    </button>
  );
}

export function Hash({ value, label, n = 10 }: { value?: string | null; label?: string; n?: number }) {
  const [copied, setCopied] = useState(false);
  if (!value) return <span className="muted">—</span>;
  return (
    <span className="hash" title={value}>
      {label && <em>{label}</em>}
      <code>{short(value, n)}</code>
      <button className="icon-btn" aria-label="Copy" onClick={() => {
        navigator.clipboard?.writeText(value);
        setCopied(true);
        setTimeout(() => setCopied(false), 1200);
      }}>
        {copied ? <Check size={13} /> : <Copy size={13} />}
      </button>
    </span>
  );
}

export function Field({ label, hint, children, error }: { label: string; hint?: string; children: ReactNode; error?: string }) {
  return (
    <label className={"field " + (error ? "has-error" : "")}>
      <span>{label}</span>
      {children}
      {error ? <small className="error-text">{error}</small> : hint && <small>{hint}</small>}
    </label>
  );
}

export function Status({ value }: { value?: string }) {
  const v = (value || "").toUpperCase();
  return <span className={"status s-" + v.toLowerCase()}>{v.replace(/_/g, " ") || "—"}</span>;
}

export function Empty({ children, icon }: { children: ReactNode; icon?: ReactNode }) {
  return (
    <div className="empty">
      {icon}
      <p>{children}</p>
    </div>
  );
}

export function KV({ rows }: { rows: [ReactNode, ReactNode][] }) {
  return (
    <dl className="kv">
      {rows.map(([k, v], i) => (
        <div key={i}>
          <dt>{k}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Persistent evidence panel showing the last API outcome (success or rejection). */
export type Outcome = { ok: boolean; title: string; detail?: string; status?: number; tx?: string; block?: number; contract?: string };
export function OutcomePanel({ outcome, onClose }: { outcome: Outcome | null; onClose: () => void }) {
  if (!outcome) return null;
  return (
    <div className={"outcome " + (outcome.ok ? "ok" : "bad")}>
      <div className="outcome-icon">{outcome.ok ? <CircleCheck /> : <AlertTriangle />}</div>
      <div>
        <b>{outcome.title}</b>
        {outcome.detail && <p>{outcome.detail}</p>}
        <div className="outcome-meta">
          {outcome.status != null && <span>HTTP {outcome.status}</span>}
          {outcome.tx && <Hash value={outcome.tx} label="tx" />}
          {outcome.block != null && <span>block #{outcome.block}</span>}
          {outcome.contract && <Hash value={outcome.contract} label="contract" n={6} />}
        </div>
      </div>
      <button className="icon-btn" aria-label="Close" onClick={onClose}><X size={14} /></button>
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="loading">
      <div className="cube-loader"><i /><i /><i /></div>
      {label && <span>{label}</span>}
    </div>
  );
}
