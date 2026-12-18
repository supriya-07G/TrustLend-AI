import { useEffect, useState } from "react";
import { Package, Users, Building2, Cpu, ListChecks, RotateCcw, Plus, RefreshCw, Timer } from "lucide-react";
import { api, inr, pct, humanize, when } from "../api";
import { useSession } from "../app";
import { Btn, Card, Empty, Field, Status, Hash, useToast } from "../ui";

export default function Admin() {
  const { session } = useSession();
  const isAdmin = session.persona.role === "admin";
  const [products, setProducts] = useState<any[]>([]);
  const [users, setUsers] = useState<any[]>([]);
  const [insts, setInsts] = useState<any[]>([]);
  const [registry, setRegistry] = useState<any>(null);
  const [jobs, setJobs] = useState<any[]>([]);
  const [dlq, setDlq] = useState<any[]>([]);
  const [np, setNp] = useState({ name: "", min_amount: "10000", max_amount: "500000", max_tenure_months: "60", rate: "11.5", base: "10" });
  const toast = useToast();

  async function load() {
    const safe = (p: Promise<any>, fallback: any) => p.catch(() => fallback);
    const [pr, us, ins, reg, jb, dl] = await Promise.all([
      safe(api("/admin/loan-products"), []),
      isAdmin ? safe(api("/admin/users"), []) : Promise.resolve([]),
      safe(api("/admin/institutions"), []),
      safe(api("/admin/model-registry"), null),
      isAdmin ? safe(api("/admin/jobs"), []) : Promise.resolve([]),
      isAdmin ? safe(api("/admin/failed-jobs"), []) : Promise.resolve([]),
    ]);
    setProducts(pr); setUsers(us); setInsts(ins); setRegistry(reg); setJobs(jb); setDlq(dl);
  }
  useEffect(() => { load(); }, []);

  async function createProduct() {
    const min = Number(np.min_amount), max = Number(np.max_amount), ten = Number(np.max_tenure_months), r = Number(np.rate);
    if (np.name.trim().length < 2) throw new Error("Product name needs 2+ characters.");
    if (!(min > 0 && max > 0 && min <= max)) throw new Error("Amounts must be positive and min ≤ max.");
    if (!Number.isInteger(ten) || ten < 1 || ten > 360) throw new Error("Tenure must be 1–360 months.");
    if (!(r >= 0 && r <= 100)) throw new Error("Rate must be 0–100%.");
    const b = Number(np.base);
    if (!(b >= 0 && b <= r)) throw new Error("Base rate must be between 0 and the list rate.");
    const res = await api("/admin/loan-products", { body: { name: np.name.trim(), min_amount: np.min_amount, max_amount: np.max_amount, max_tenure_months: ten, interest_rate_bps: Math.round(r * 100), base_rate_bps: Math.round(b * 100) } });
    toast({ kind: "ok", title: "Loan product created", body: `${res.name} (${res.product_id}) is now offered to borrowers` });
    setNp({ ...np, name: "" });
    load();
  }
  async function replay(id: string) {
    const r = await api(`/admin/failed-jobs/${id}/replay`, { method: "POST" });
    toast({ kind: "ok", title: "Job replayed", body: `${r.job_id} → ${r.status}` });
    load();
  }

  return (
    <div className="page">
      <div className="page-head">
        <div><div className="eyebrow">{isAdmin ? "Platform administrator" : "Auditor (read-only oversight)"}</div><h1>Administration</h1></div>
        <Btn variant="ghost" onClick={load}><RefreshCw size={15} /> Refresh</Btn>
      </div>
      <div className="grid-2">
        <Card title="Loan products" icon={<Package size={18} />} sub="Borrowers see active products on the application form">
          {products.length === 0 ? <Empty>No products configured.</Empty> : (
            <table className="table">
              <thead><tr><th>Product</th><th>Amount range</th><th>Max tenure</th><th>Rate</th><th>Base (floor)</th><th /></tr></thead>
              <tbody>{products.map((p) => (
                <tr key={p.product_id}><td><b>{p.name}</b><small>{p.product_id}</small></td><td>{inr(p.min_amount)} – {inr(p.max_amount)}</td><td>{p.max_tenure_months} mo</td><td>{pct(p.interest_rate_bps)}</td><td>{isAdmin ? <BaseRateCell p={p} onSaved={load} /> : p.base_rate_bps != null ? pct(p.base_rate_bps) : "platform"}</td><td><Status value={p.active ? "ACTIVE" : "INACTIVE"} /></td></tr>
              ))}</tbody>
            </table>
          )}
          {isAdmin && (
            <div className="neg-form">
              <div className="form-grid">
                <Field label="Name"><input value={np.name} onChange={(e) => setNp({ ...np, name: e.target.value })} placeholder="e.g. Student Starter" /></Field>
                <Field label="Rate (% p.a.)"><input value={np.rate} onChange={(e) => setNp({ ...np, rate: e.target.value })} /></Field>
                <Field label="Base rate / negotiation floor (%)"><input value={np.base} onChange={(e) => setNp({ ...np, base: e.target.value })} /></Field>
                <Field label="Min amount (₹)"><input value={np.min_amount} onChange={(e) => setNp({ ...np, min_amount: e.target.value })} /></Field>
                <Field label="Max amount (₹)"><input value={np.max_amount} onChange={(e) => setNp({ ...np, max_amount: e.target.value })} /></Field>
                <Field label="Max tenure (months)"><input value={np.max_tenure_months} onChange={(e) => setNp({ ...np, max_tenure_months: e.target.value })} /></Field>
              </div>
              <Btn onClick={createProduct}><Plus size={15} /> Create product</Btn>
            </div>
          )}
        </Card>
        <div className="stack">
          <OtpSettingsCard canEdit={isAdmin} />
          <Card title="Model registry" icon={<Cpu size={18} />} sub="Artifacts are checksum-verified at startup; a tampered model refuses to load">
            {registry ? Object.entries(registry).map(([k, v]: any) => (
              <div key={k} className="registry">
                <div className="offer-top"><b>{humanize(k)} model</b><Status value={v.status} /></div>
                <small>{v.model_name || "XGBoost"} v{v.model_version} · <code>{v.artifact_path}</code></small>
                {v.checksum_sha256 && <Hash value={v.checksum_sha256} label="sha256" />}
                {v.error && <small className="bad-text">{v.error}</small>}
              </div>
            )) : <Empty>Registry unavailable.</Empty>}
          </Card>
          <Card title="Institutions" icon={<Building2 size={18} />}>
            {insts.length === 0 ? <p className="muted">No institutions seeded in this database. Demo officers belong to <code>bank_issuing</code> and <code>bank_partner_1</code>.</p> :
              insts.map((i) => <div className="id-row" key={i.institution_id}><span>{i.institution_id}</span><b>{i.name} · {humanize(i.institution_type)}</b></div>)}
          </Card>
        </div>
      </div>
      {isAdmin && (
        <div className="grid-2">
          <Card title="Demo users & permissions" icon={<Users size={18} />}>
            <table className="table">
              <thead><tr><th>User</th><th>Role</th><th>Institution</th><th>Permissions</th></tr></thead>
              <tbody>{users.map((u) => (
                <tr key={u.user_id}><td><b>{u.user_id}</b></td><td>{humanize(u.role)}</td><td>{u.institution_id || "—"}</td><td>{u.institution_permissions.map((p: string) => <span key={p} className="tag">{humanize(p)}</span>)}</td></tr>
              ))}</tbody>
            </table>
          </Card>
          <Card title="Event queue (transactional outbox)" icon={<ListChecks size={18} />} sub="Run `python -m backend.worker` to process jobs">
            <div className="chips">
              {["QUEUED", "PROCESSING", "COMPLETED", "DEAD_LETTER"].map((s) => (
                <span key={s} className="chip static">{humanize(s)} · {jobs.filter((j) => j.status === s).length}</span>
              ))}
            </div>
            <div className="ledger compact">
              {jobs.slice(0, 12).map((j) => (
                <div className="ledger-row" key={j.job_id}><div><b>{j.event_type}</b><small>{j.queue_name} · attempts {j.attempts}</small></div><Status value={j.status} /></div>
              ))}
              {jobs.length === 0 && <Empty>No jobs yet.</Empty>}
            </div>
            <h4>Dead-letter queue</h4>
            {dlq.length === 0 ? <p className="muted">Empty — nothing failed permanently.</p> : dlq.map((j) => (
              <div className="ledger-row" key={j.job_id}><div><b>{j.event_type}</b><small>{j.last_error}</small></div><Btn small variant="ghost" onClick={() => replay(j.job_id)}><RotateCcw size={13} /> Replay</Btn></div>
            ))}
          </Card>
        </div>
      )}
    </div>
  );
}

function BaseRateCell({ p, onSaved }: { p: any; onSaved: () => void }) {
  const toast = useToast();
  const [v, setV] = useState(p.base_rate_bps != null ? String(p.base_rate_bps / 100) : "");
  const [busy, setBusy] = useState(false);
  const bps = Math.round(Number(v) * 100);
  const bad = v.trim() === "" || !(Number(v) >= 0) || bps > p.interest_rate_bps;
  const changed = bps !== p.base_rate_bps;
  async function save() {
    setBusy(true);
    try {
      await api(`/admin/loan-products/${p.product_id}`, { method: "PATCH", body: { base_rate_bps: bps } });
      toast({ kind: "ok", title: `Base rate for ${p.name} is now ${v}%`, body: "Counter-proposals and offers below it are refused." });
      onSaved();
    } catch (e: any) { toast({ kind: "err", title: "Base rate not saved", body: e.message }); }
    finally { setBusy(false); }
  }
  return (
    <span className="base-cell">
      <input value={v} onChange={(e) => setV(e.target.value)} placeholder="9" title="Negotiation floor, % p.a." />%
      {changed && !bad && <button className="icon-btn" disabled={busy} onClick={save} title="Save base rate">✓</button>}
    </span>
  );
}

function OtpSettingsCard({ canEdit }: { canEdit: boolean }) {
  const toast = useToast();
  const [cfg, setCfg] = useState<any>(null);
  const [secs, setSecs] = useState(180);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  async function load() {
    try { const c = await api("/admin/settings/otp"); setCfg(c); setSecs(c.otp_ttl_seconds); } catch { setCfg(null); }
  }
  useEffect(() => { load(); }, []);
  if (!cfg) return null;
  const fmt = (s: number) => (s % 60 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${s / 60} min`);
  const options: number[] = [];
  for (let v = cfg.min_seconds; v <= cfg.max_seconds; v += cfg.step_seconds) options.push(v);
  async function save() {
    if (reason.trim().length < 5) { toast({ kind: "err", title: "Add a reason", body: "At least 5 characters, kept in the change log." }); return; }
    setBusy(true);
    try {
      await api("/admin/settings/otp", { method: "PUT", body: { seconds: secs, reason: reason.trim() } });
      toast({ kind: "ok", title: `Email codes now expire after ${fmt(secs)}`, body: "Applies to codes sent from now on." });
      setReason(""); load();
    } catch (e: any) { toast({ kind: "err", title: "Setting not changed", body: e.message }); }
    finally { setBusy(false); }
  }
  return (
    <Card title="Email code time limit" icon={<Timer size={18} />} sub="How long a sign-in or money-action code stays valid">
      <div className="otp-setting">
        <div className="otp-now"><b>{fmt(cfg.otp_ttl_seconds)}</b><small>{cfg.updated_by ? `set by ${cfg.updated_by} · ${when(cfg.updated_at)}` : "default"}</small></div>
        {canEdit && (
          <div className="form-grid">
            <Field label="New time limit">
              <select value={secs} onChange={(e) => setSecs(Number(e.target.value))}>
                {options.map((v) => <option key={v} value={v}>{fmt(v)}</option>)}
              </select>
            </Field>
            <Field label="Reason"><input value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Users on slow mobile networks" /></Field>
          </div>
        )}
        {canEdit && <Btn small onClick={save} disabled={busy || secs === cfg.otp_ttl_seconds}>{busy ? "Saving…" : "Save time limit"}</Btn>}
        {cfg.history.length > 0 && (
          <ol className="limit-history">
            {cfg.history.map((h: any, i: number) => (
              <li key={i}><b>{fmt(Number(h.old))} → {fmt(Number(h.new))}</b><span>{h.by} · {when(h.at)}</span><em>{h.reason}</em></li>
            ))}
          </ol>
        )}
      </div>
    </Card>
  );
}
