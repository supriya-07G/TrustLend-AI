import { useEffect, useState } from "react";
import { Gauge, History, Pencil, RefreshCw, Save, ShieldAlert, X } from "lucide-react";
import { api, inr, when, humanize } from "../api";
import { useSession } from "../app";
import { Btn, Card, Empty, Spinner } from "../ui";
import { useToast } from "../ui";

export function LimitMeter({ limit, used }: { limit: number; used: number }) {
  const pct = limit > 0 ? Math.min(100, (used / limit) * 100) : 100;
  const tone = pct >= 90 ? "bad" : pct >= 70 ? "warn" : "ok";
  return (
    <div className="limit-meter">
      <div className={"limit-bar " + tone}><span style={{ width: pct + "%" }} /></div>
      <small>{inr(used)} used of {inr(limit)} · {pct.toFixed(0)}%</small>
    </div>
  );
}

/** Borrower-facing card: limit, used, available. */
export function MyLimitCard() {
  const [s, setS] = useState<any>(null);
  useEffect(() => { api("/credit-limits/me").then(setS).catch(() => setS(null)); }, []);
  if (!s) return null;
  return (
    <Card title="Your borrowing limit" icon={<Gauge size={18} />}
      sub={s.is_default ? "Platform default limit · your lender can review it" : `Set by ${humanize(s.updated_role)} ${s.updated_by} · ${s.reason}`}>
      <div className="limit-figures">
        <div><small>Limit</small><b>{inr(s.limit_amount)}</b></div>
        <div><small>In use</small><b>{inr(s.used_amount)}</b></div>
        <div><small>Available to borrow</small><b className="ok-text">{inr(s.available_amount)}</b></div>
      </div>
      <LimitMeter limit={Number(s.limit_amount)} used={Number(s.used_amount)} />
      <p className="muted small">Counts pending applications and the outstanding balance of active loans. Closed and rejected loans don't count.</p>
    </Card>
  );
}

export default function Limits() {
  const { session } = useSession();
  const toast = useToast();
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState("");
  const [edit, setEdit] = useState<string | null>(null);
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [hist, setHist] = useState<{ id: string; rows: any[] } | null>(null);
  const [q, setQ] = useState("");

  async function load() {
    setErr("");
    try { setData(await api("/credit-limits")); } catch (e: any) { setErr(e.message); }
  }
  useEffect(() => { load(); }, []);

  function startEdit(b: any) {
    setEdit(b.borrower_id); setAmount(String(Math.round(Number(b.limit_amount)))); setReason("");
  }
  const cap = Number(data?.your_cap || 0);
  const amt = Number(amount);
  const formErr = !/^\d+$/.test(amount.trim()) ? "Whole rupees only." : amt > cap ? `Your role can set up to ${inr(cap)}.` : reason.trim().length < 5 ? "Give a reason (at least 5 characters) for the audit trail." : "";

  async function save(b: any) {
    if (formErr) return;
    setSaving(true);
    try {
      const r = await api(`/credit-limits/${b.borrower_id}`, { method: "PUT", body: { limit_amount: amount.trim(), reason: reason.trim() } });
      toast({ kind: r.warning ? "err" : "ok", title: `Limit for ${b.name} is now ${inr(r.limit_amount)}`, body: r.warning || "Recorded in the limit history." });
      setEdit(null);
      await load();
      if (hist?.id === b.borrower_id) showHistory(b.borrower_id);
    } catch (e: any) {
      toast({ kind: "err", title: "Limit not changed", body: e.message });
    } finally { setSaving(false); }
  }
  async function showHistory(id: string) {
    try { const d = await api(`/credit-limits/${id}`); setHist({ id, rows: d.history }); }
    catch (e: any) { toast({ kind: "err", title: "Could not load history", body: e.message }); }
  }

  const rows = (data?.borrowers || []).filter((b: any) =>
    !q || [b.name, b.business, b.borrower_id, b.email].join(" ").toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="eyebrow">{humanize(session.persona.role)} · credit governance</div>
          <h1>Borrower limits</h1>
          <p className="muted">The most each borrower may owe at once across all open loans. The server checks it when a borrower applies and when a lender approves or makes an offer.</p>
        </div>
        <div className="row-actions"><Btn variant="ghost" onClick={load}><RefreshCw size={15} /> Refresh</Btn></div>
      </div>

      {data && (
        <div className="role-note">
          Default limit {inr(data.default_limit)}.{" "}
          {data.can_edit ? <>You can set limits up to <b>{inr(data.your_cap)}</b>. Changes need a reason, ask for an email code, and are kept in an audit history.</> : <>Read-only for auditors.</>}
        </div>
      )}

      <Card title="Borrowers" icon={<Gauge size={18} />} sub={data ? `${rows.length} borrowers` : undefined}
        actions={<input className="search" placeholder="Search name, business, id" value={q} onChange={(e) => setQ(e.target.value)} />}>
        {err ? <Empty icon={<ShieldAlert />}>{err}</Empty> : !data ? <Spinner label="Loading limits…" /> : rows.length === 0 ? <Empty>No borrowers match.</Empty> : (
          <div className="limit-table">
            {rows.map((b: any) => (
              <div key={b.borrower_id} className={"limit-row" + (edit === b.borrower_id ? " editing" : "")}>
                <div className="limit-who">
                  <b>{b.name}</b>
                  <small>{b.business || "—"} · <code>{b.borrower_id}</code></small>
                </div>
                <div className="limit-nums">
                  <span><small>Limit</small>{inr(b.limit_amount)}{b.is_default && <em className="muted"> default</em>}</span>
                  <span><small>Available</small><b className={Number(b.available_amount) === 0 ? "bad-text" : "ok-text"}>{inr(b.available_amount)}</b></span>
                </div>
                <LimitMeter limit={Number(b.limit_amount)} used={Number(b.used_amount)} />
                <div className="row-actions end">
                  <button className="icon-btn" title="History" onClick={() => (hist?.id === b.borrower_id ? setHist(null) : showHistory(b.borrower_id))}><History size={16} /></button>
                  {data.can_edit && edit !== b.borrower_id && <Btn small variant="ghost" onClick={() => startEdit(b)}><Pencil size={14} /> Change</Btn>}
                </div>

                {edit === b.borrower_id && (
                  <div className="limit-edit">
                    <label className="field">New limit (₹)
                      <input inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} />
                    </label>
                    <label className="field grow">Reason (kept in the audit history)
                      <input value={reason} maxLength={300} placeholder="e.g. Annual review: GST turnover up 40%, clean repayments" onChange={(e) => setReason(e.target.value)} />
                    </label>
                    <div className="row-actions end">
                      <Btn small variant="ghost" onClick={() => setEdit(null)}><X size={14} /> Cancel</Btn>
                      <Btn small onClick={() => save(b)} disabled={!!formErr || saving}><Save size={14} /> {saving ? "Saving…" : "Save limit"}</Btn>
                    </div>
                    {formErr && amount && <small className="error-text">{formErr}</small>}
                    {!formErr && amt < Number(b.used_amount) && <small className="warn-text">Below current exposure ({inr(b.used_amount)}): new borrowing will be blocked until repaid.</small>}
                  </div>
                )}

                {hist?.id === b.borrower_id && (
                  <ol className="limit-history">
                    {hist.rows.length === 0 ? <li className="muted">No changes yet. Using the platform default.</li> : hist.rows.map((h, i) => (
                      <li key={i}>
                        <b>{h.old_amount ? `${inr(h.old_amount)} → ` : ""}{inr(h.new_amount)}</b>
                        <span>{humanize(h.changed_role)} {h.changed_by} · {when(h.created_at)}</span>
                        <em>{h.reason}</em>
                      </li>
                    ))}
                  </ol>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
