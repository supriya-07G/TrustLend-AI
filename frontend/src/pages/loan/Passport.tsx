import { useEffect, useState } from "react";
import { BadgeCheck, Check, X, Download, Brain, FileText, Users, Fingerprint } from "lucide-react";
import { api, inr, humanize } from "../../api";
import { Card, Hash, Spinner, Status, Btn } from "../../ui";
import { useLoan } from "../LoanDetail";

const LABELS: Record<string, string> = {
  identity_verified: "Viewer identity verified",
  genuine_borrower_risk_completed: "Genuine AI risk assessment",
  documents_stored_count: "Documents stored on IPFS",
  maker_checker_authorized: "Maker-checker authorised",
  escrow_funded: "Escrow fully funded",
  open_disputes_count: "Open disputes",
  audit_chain_verified: "Audit chain verified",
};

export default function Passport() {
  const { loan, events } = useLoan();
  const [p, setP] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    api(`/loans/${loan.loan_id}/trust-passport`).then(setP).catch((e) => setErr(e.message));
  }, [loan.loan_id, events.length]);
  if (err) return <Card title="Trust passport"><p className="bad-text">{err}</p></Card>;
  if (!p) return <Spinner label="Assembling verifiable evidence…" />;

  const checks = Object.entries(p.trust_checks);
  const good = (k: string, v: any) => (k === "open_disputes_count" ? v === 0 : k === "documents_stored_count" ? v > 0 : !!v);
  const score = checks.filter(([k, v]) => good(k, v)).length;

  function download() {
    const blob = new Blob([JSON.stringify(p, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${loan.loan_id}_trust_passport.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  return (
    <div className="passport">
      <div className="passport-card">
        <div className="passport-head">
          <BadgeCheck size={28} />
          <div>
            <small>TrustLend trust passport</small>
            <h2>{p.loan_id}</h2>
            <Status value={p.status} /> <code>{p.internal_state}</code>
          </div>
          <div className="passport-score"><b>{score}/{checks.length}</b><small>checks passing</small></div>
        </div>
        <div className="passport-grid">
          {checks.map(([k, v]: any, i) => (
            <div key={k} className={"pcheck " + (good(k, v) ? "ok" : "no")} style={{ animationDelay: i * 90 + "ms" }}>
              <span>{good(k, v) ? <Check size={14} /> : <X size={14} />}</span>
              <div><b>{LABELS[k] || humanize(k)}</b><small>{typeof v === "boolean" ? (v ? "yes" : "no") : String(v)}</small></div>
            </div>
          ))}
        </div>
        <div className="passport-money">
          <div><small>Requested</small><b>{inr(p.requested_amount)}</b></div>
          <div><small>Escrow</small><b>{inr(p.escrow_balance)}</b></div>
          <div><small>Outstanding</small><b>{inr(p.outstanding_balance)}</b></div>
        </div>
        <Btn variant="ghost" onClick={download}><Download size={15} /> Download passport JSON</Btn>
      </div>
      <div className="grid-2">
        <Card title="AI evidence" icon={<Brain size={18} />}>
          {p.borrower_risk ? (
            <p>Borrower: <span className={"pill " + p.borrower_risk.risk_category?.toLowerCase()}>{p.borrower_risk.risk_category}</span> {Number(p.borrower_risk.risk_score).toFixed(2)} · {p.borrower_risk.model_name} v{p.borrower_risk.model_version} · genuine: {String(p.borrower_risk.is_genuine)}</p>
          ) : <p className="muted">No borrower assessment.</p>}
          {p.lender_advisory_risk ? (
            <p>Institution (advisory): <span className={"pill " + p.lender_advisory_risk.risk_category?.toLowerCase()}>{p.lender_advisory_risk.risk_category}</span> {Number(p.lender_advisory_risk.risk_score).toFixed(4)}</p>
          ) : <p className="muted">No institution advisory score.</p>}
        </Card>
        <Card title="Document evidence" icon={<FileText size={18} />}>
          {p.documents.length === 0 && <p className="muted">No documents.</p>}
          {p.documents.map((d: any) => (
            <div key={d.document_id} className="pdoc">
              <div><b>{humanize(d.document_type)}</b> <Status value={d.analysis_status || "PENDING"} /></div>
              <Hash value={d.cid} label="CID" n={10} />
              {d.discrepancies?.length > 0 && <small className="warn-text">{d.discrepancies.join(" · ")}</small>}
            </div>
          ))}
        </Card>
        <Card title="Institutions" icon={<Users size={18} />}>
          <p>Issuer: <b>{p.issuing_institution_id}</b></p>
          {p.participations.map((x: any) => <p key={x.institution_id}>{x.institution_id}: {Number(x.share_percent)}% · {x.status}</p>)}
          {p.advisories.map((a: any) => <p key={a.advisory_id} className="muted">Advisory ({a.author_role}): {humanize(a.recommendation)}</p>)}
        </Card>
        <Card title="Audit verification" icon={<Fingerprint size={18} />}>
          <p className={p.audit_verification.verified ? "ok-text" : "bad-text"}>{p.audit_verification.reason}</p>
          <p className="muted">{p.audit_verification.event_count} events</p>
          {p.audit_verification.head_hash && <Hash value={p.audit_verification.head_hash} label="head hash" />}
        </Card>
      </div>
    </div>
  );
}
