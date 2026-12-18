import { useState } from "react";
import { Scale, Flag, Undo2, NotebookPen, CheckCheck } from "lucide-react";
import { api, when, humanize } from "../../api";
import { Btn, Card, Empty, Field, Status } from "../../ui";
import { useLoan, canAct, RoleNote } from "../LoanDetail";

export default function Review() {
  const { loan, wf, role, me, act } = useLoan();
  const [field, setField] = useState("monthly_income");
  const [reason, setReason] = useState("");
  const [resolution, setResolution] = useState<Record<string, string>>({});
  const [wreason, setWreason] = useState("");
  const [adv, setAdv] = useState("");
  const [rec, setRec] = useState("PROCEED");
  const terminal = ["REJECTED", "CLOSED"].includes(loan.status);

  return (
    <div className="grid-2">
      <div className="stack">
        <Card title="Disputes" icon={<Flag size={18} />} sub="Disrupted path: escrow stays locked until a human resolves the dispute">
          {canAct(role, "borrower", "lender", "auditor") && !terminal ? (
            <div className="neg-form">
              <div className="form-grid">
                <Field label="Disputed field">
                  <select value={field} onChange={(e) => setField(e.target.value)}>
                    {["monthly_income", "requested_amount", "interest_rate", "tenure_months", "document_evidence", "repayment"].map((f) => <option key={f} value={f}>{humanize(f)}</option>)}
                  </select>
                </Field>
                <Field label="Reason"><input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Payroll record shows a different income" /></Field>
              </div>
              <Btn variant="danger" onClick={async () => {
                if (reason.trim().length < 3) throw new Error("Describe the dispute (3+ characters).");
                await act("Dispute", () => api(`/loans/${loan.loan_id}/disputes`, { body: { reason: reason.trim(), disputed_field: field } }), { success: "Dispute opened — release is now blocked" });
                setReason("");
              }}><Flag size={15} /> Open dispute</Btn>
            </div>
          ) : terminal ? <p className="muted">This loan is {loan.status.toLowerCase()}; disputes are closed.</p> : <RoleNote roles={["borrower", "lender", "auditor"]} />}
          <div className="proposals">
            {wf.disputes.length === 0 && <Empty>No disputes raised.</Empty>}
            {wf.disputes.map((d: any) => (
              <div key={d.dispute_id} className={"proposal " + d.status.toLowerCase()}>
                <div className="offer-top"><b>{humanize(d.disputed_field || "general")}</b><Status value={d.status} /></div>
                <p>“{d.reason}”</p>
                <small className="muted">raised by {d.raised_by} · {when(d.created_at)}</small>
                {d.status === "OPEN" && canAct(role, "lender", "auditor", "admin") && (
                  <div className="respond">
                    <input placeholder={d.raised_by === me.user_id ? "You raised this — another reviewer must resolve" : "Resolution note"} value={resolution[d.dispute_id] || ""}
                      onChange={(e) => setResolution((r) => ({ ...r, [d.dispute_id]: e.target.value }))} />
                    <Btn small variant="ok" onClick={() => act("Resolution", () => api(`/loans/${loan.loan_id}/disputes/${d.dispute_id}/resolve`, {
                      body: { resolution: (resolution[d.dispute_id] || "").trim() || "Reviewed evidence with both parties; resolved" },
                    }), { success: "Dispute resolved — loan returns to its prior stage" })}><CheckCheck size={14} /> Resolve</Btn>
                  </div>
                )}
              </div>
            ))}
          </div>
        </Card>
        <Card title="Withdraw application" icon={<Undo2 size={18} />} sub="Before disbursement only; the loan moves to withdrawal review">
          {!canAct(role, "borrower", "lender") ? <RoleNote roles={["borrower", "lender"]} /> :
            ["ACTIVE", "CLOSED", "REJECTED"].includes(loan.status) ? <p className="muted">Not available for a {loan.status.toLowerCase()} loan — try it to see the server refuse.</p> : null}
          {canAct(role, "borrower", "lender") && (
            <div className="row-actions wrap end">
              <Field label="Reason"><input value={wreason} onChange={(e) => setWreason(e.target.value)} placeholder="e.g. Found a better rate elsewhere" /></Field>
              <Btn variant="danger" onClick={() => {
                if (wreason.trim().length < 3) throw new Error("Give a reason (3+ characters).");
                return act("Withdrawal", () => api(`/loans/${loan.loan_id}/withdraw`, { body: { reason: wreason.trim() } }), { success: "Withdrawal requested" });
              }}><Undo2 size={15} /> Withdraw</Btn>
            </div>
          )}
        </Card>
      </div>
      <Card title="Advisories" icon={<NotebookPen size={18} />} sub="Auditor and lender notes attached to the loan's trust record">
        {canAct(role, "auditor", "lender") ? (
          <div className="neg-form">
            <Field label="Recommendation">
              <div className="seg">
                {["PROCEED", "HOLD", "REQUEST_EVIDENCE"].map((r) => <button key={r} className={rec === r ? "on" : ""} onClick={() => setRec(r)}>{humanize(r)}</button>)}
              </div>
            </Field>
            <Field label="Advisory"><textarea rows={3} value={adv} onChange={(e) => setAdv(e.target.value)} placeholder="e.g. Income evidence is grounded on page 1; proceed." /></Field>
            <Btn variant="violet" onClick={async () => {
              if (adv.trim().length < 3) throw new Error("Write the advisory (3+ characters).");
              await act("Advisory", () => api(`/loans/${loan.loan_id}/advisories`, { body: { advisory_text: adv.trim(), recommendation: rec } }), { success: "Advisory filed" });
              setAdv("");
            }}><NotebookPen size={15} /> File advisory</Btn>
          </div>
        ) : <RoleNote roles={["auditor", "lender"]} />}
        <div className="proposals">
          {wf.advisories.length === 0 && <Empty icon={<Scale />}>No advisories yet.</Empty>}
          {wf.advisories.map((a: any) => (
            <div key={a.advisory_id} className={"proposal " + (a.recommendation === "PROCEED" ? "approved" : a.recommendation === "HOLD" ? "rejected" : "pending")}>
              <div className="offer-top"><b>{humanize(a.recommendation)}</b><small>{a.author_role} · {a.author_id}</small></div>
              <p>{a.advisory_text}</p>
              <small className="muted">{when(a.created_at)}</small>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
