import Artwork from "../Artwork";
import { useEffect, useMemo, useState } from "react";
import { FilePlus2, Wallet, Clock, CheckCircle2, ShieldCheck, Fingerprint, RefreshCw, ArrowRight, Layers, AlertTriangle } from "lucide-react";
import { api, decodeCredential, inr, when, humanize } from "../api";
import { useSession, navigate } from "../app";
import { CountUp } from "../fx";
import { Card, Empty, Hash, Spinner, Status, Btn } from "../ui";
import { progressOf } from "./lifecycle";
import { MyLimitCard } from "./Limits";

const FILTERS = ["ALL", "SUBMITTED", "UNDER_REVIEW", "APPROVED", "ACTIVE", "CLOSED", "DISPUTED", "REJECTED"];

export default function Dashboard() {
  const { session } = useSession();
  const role = session.persona.role;
  const [loans, setLoans] = useState<any[] | null>(null);
  const [filter, setFilter] = useState("ALL");
  const [system, setSystem] = useState<any>(null);
  const [err, setErr] = useState("");

  async function load() {
    setErr("");
    try {
      setLoans(await api("/loans"));
      if (role === "admin" || role === "auditor") setSystem(await api("/admin/system-status"));
    } catch (e: any) {
      setErr(e.message);
      setLoans([]);
    }
  }
  useEffect(() => {
    load();
  }, []);

  const stats = useMemo(() => {
    const xs = loans || [];
    return {
      total: xs.length,
      review: xs.filter((l) => ["SUBMITTED", "UNDER_REVIEW"].includes(l.status)).length,
      approved: xs.filter((l) => l.status === "APPROVED").length,
      active: xs.filter((l) => l.status === "ACTIVE").length,
      outstanding: xs.filter((l) => l.status === "ACTIVE").reduce((n, l) => n + Number(l.outstanding_balance), 0),
      volume: xs.reduce((n, l) => n + Number(l.requested_amount), 0),
      closed: xs.filter((l) => l.status === "CLOSED").length,
      disputed: xs.filter((l) => l.status === "DISPUTED").length,
    };
  }, [loans]);

  const shown = (loans || []).filter((l) => filter === "ALL" || l.status === filter);
  const cred = session.persona.auth === "signed" ? decodeCredential(session.token) : null;
  const greet = { borrower: "Your loans", lender: "Credit desk", auditor: "Verification console", admin: "Platform overview" }[role];

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="eyebrow">{humanize(role)} workspace · {session.identity.user_id}</div>
          <h1>{greet}</h1>
        </div>
        <div className="row-actions">
          <Btn variant="ghost" onClick={load}><RefreshCw size={15} /> Refresh</Btn>
          {role === "borrower" && <Btn onClick={() => navigate("/apply")}><FilePlus2 size={16} /> New application</Btn>}
        </div>
      </div>

      <Artwork role={role} />
      <div className="stats">
        <Stat icon={<Layers />} label={role === "borrower" ? "My applications" : "Applications in scope"} value={stats.total} />
        <Stat icon={<Clock />} label="Awaiting review" value={stats.review} tone="warn" />
        <Stat icon={<CheckCircle2 />} label="Approved / active" value={stats.approved + stats.active} tone="ok" />
        <Stat icon={<Wallet />} label="Outstanding on-chain" value={stats.outstanding} money tone="violet" />
      </div>

      {role === "borrower" && <MyLimitCard />}

      <div className="grid-2-1">
        <Card title="Loan applications" icon={<Layers size={18} />} sub={`${shown.length} shown · scoped by your role and institution on the server`}
          actions={
            <div className="chips">
              {FILTERS.map((f) => (
                <button key={f} className={"chip " + (filter === f ? "on" : "")} onClick={() => setFilter(f)}>{humanize(f)}</button>
              ))}
            </div>
          }>
          {loans == null ? <Spinner label="Loading loans from the API…" /> : err ? (
            <Empty icon={<AlertTriangle />}>{err}</Empty>
          ) : shown.length === 0 ? (
            <Empty icon={<FilePlus2 />}>
              {role === "borrower" ? "No applications yet. Start one to see the full lifecycle." :
                role === "lender" && session.identity.institution_id !== "bank_issuing" ? "No loans have allocated a credit share to your bank yet." :
                  "No applications match this filter yet."}
              {role === "borrower" && <><br /><button className="link" onClick={() => navigate("/apply")}>Create an application →</button></>}
            </Empty>
          ) : (
            <div className="loan-list">
              {shown.map((l, i) => {
                const p = progressOf(l);
                return (
                  <button key={l.loan_id} className="loan-row" style={{ animationDelay: i * 40 + "ms" }} onClick={() => navigate("/loan/" + l.loan_id)}>
                    <div className="loan-main">
                      <b>{humanize(l.purpose)}</b>
                      <small>{l.loan_id} · {l.borrower_id} · {when(l.created_at)}</small>
                      <div className="mini-progress"><i style={{ width: p.pct + "%" }} /></div>
                      <small className="muted">{p.label}</small>
                    </div>
                    <div className="loan-amt">
                      <b>{inr(l.requested_amount)}</b>
                      <small>{l.tenure_months} months</small>
                    </div>
                    <div className="loan-risk">
                      {l.risk ? <span className={"pill " + l.risk.risk_category.toLowerCase()}>{l.risk.risk_category} risk</span> : <span className="pill none">Not scored</span>}
                      <small>{l.documents.length} doc{l.documents.length === 1 ? "" : "s"} on IPFS</small>
                    </div>
                    <Status value={l.stage} />
                    <ArrowRight className="go" size={18} />
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        <div className="stack">
          <Card title="Identity proof" icon={<Fingerprint size={18} />} sub="Verified by the backend on every request">
            <div className="idcard">
              <div className="id-row"><span>Subject</span><b>{session.identity.user_id}</b></div>
              <div className="id-row"><span>Role</span><b>{humanize(session.identity.role)}</b></div>
              {session.identity.institution_id && <div className="id-row"><span>Institution</span><b>{session.identity.institution_id}</b></div>}
              <div className="id-row"><span>Verified</span><b className="ok-text"><ShieldCheck size={14} /> {String(session.identity.verified_identity)}</b></div>
              {cred ? (
                <>
                  <div className="id-row"><span>Credential</span><b>Ed25519 signed</b></div>
                  <div className="id-row"><span>Expires</span><b>{new Date(cred.claims.exp * 1000).toLocaleTimeString()}</b></div>
                  <div className="id-row"><span>Signature</span><Hash value={cred.signatureHex} n={8} /></div>
                </>
              ) : (
                <div className="id-row"><span>Credential</span><b>Institution demo token</b></div>
              )}
            </div>
          </Card>
          {system && (
            <Card title="System health" icon={<ShieldCheck size={18} />}>
              <div className="id-row"><span>Queued jobs</span><b>{system.queue_counts.queued}</b></div>
              <div className="id-row"><span>Dead-letter jobs</span><b className={system.queue_counts.dead_letter ? "bad-text" : ""}>{system.queue_counts.dead_letter}</b></div>
              {Object.entries(system.models).map(([k, v]: any) => (
                <div className="id-row" key={k}><span>{humanize(k)} model</span><b className={v.status === "READY" ? "ok-text" : "bad-text"}>{v.status} · v{v.model_version}</b></div>
              ))}
            </Card>
          )}
          <Card title="Portfolio" icon={<Wallet size={18} />}>
            <div className="id-row"><span>Total requested</span><b>{inr(stats.volume)}</b></div>
            <div className="id-row"><span>Closed (fully repaid)</span><b>{stats.closed}</b></div>
            <div className="id-row"><span>In dispute / review</span><b>{stats.disputed}</b></div>
          </Card>
        </div>
      </div>
    </div>
  );
}

function Stat({ icon, label, value, money, tone = "cyan" }: { icon: any; label: string; value: number; money?: boolean; tone?: string }) {
  return (
    <div className={"stat t-" + tone}>
      <span className="stat-icon">{icon}</span>
      <div>
        <b><CountUp value={value} format={(n) => (money ? inr(Math.round(n)) : Math.round(n).toString())} /></b>
        <small>{label}</small>
      </div>
    </div>
  );
}
