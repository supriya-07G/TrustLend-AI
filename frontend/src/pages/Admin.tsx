import { useEffect, useState } from "react";
import { Package, Users, Building2, Cpu, ListChecks, RotateCcw, Plus, RefreshCw } from "lucide-react";
import { api, inr, pct, humanize } from "../api";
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
  const [np, setNp] = useState({ name: "", min_amount: "10000", max_amount: "500000", max_tenure_months: "60", rate: "11.5" });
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
    const res = await api("/admin/loan-products", { body: { name: np.name.trim(), min_amount: np.min_amount, max_amount: np.max_amount, max_tenure_months: ten, interest_rate_bps: Math.round(r * 100) } });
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
              <thead><tr><th>Product</th><th>Amount range</th><th>Max tenure</th><th>Rate</th><th /></tr></thead>
              <tbody>{products.map((p) => (
                <tr key={p.product_id}><td><b>{p.name}</b><small>{p.product_id}</small></td><td>{inr(p.min_amount)} – {inr(p.max_amount)}</td><td>{p.max_tenure_months} mo</td><td>{pct(p.interest_rate_bps)}</td><td><Status value={p.active ? "ACTIVE" : "INACTIVE"} /></td></tr>
              ))}</tbody>
            </table>
          )}
          {isAdmin && (
            <div className="neg-form">
              <div className="form-grid">
                <Field label="Name"><input value={np.name} onChange={(e) => setNp({ ...np, name: e.target.value })} placeholder="e.g. Student Starter" /></Field>
                <Field label="Rate (% p.a.)"><input value={np.rate} onChange={(e) => setNp({ ...np, rate: e.target.value })} /></Field>
                <Field label="Min amount (₹)"><input value={np.min_amount} onChange={(e) => setNp({ ...np, min_amount: e.target.value })} /></Field>
                <Field label="Max amount (₹)"><input value={np.max_amount} onChange={(e) => setNp({ ...np, max_amount: e.target.value })} /></Field>
                <Field label="Max tenure (months)"><input value={np.max_tenure_months} onChange={(e) => setNp({ ...np, max_tenure_months: e.target.value })} /></Field>
              </div>
              <Btn onClick={createProduct}><Plus size={15} /> Create product</Btn>
            </div>
          )}
        </Card>
        <div className="stack">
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
