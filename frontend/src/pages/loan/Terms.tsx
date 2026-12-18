import { useEffect, useState } from "react";
import { Gavel, FileSignature, MessagesSquare, Check, X, Send, AlertTriangle, Handshake } from "lucide-react";
import { api, inr, when, humanize } from "../../api";
import { Btn, Card, Empty, Field, Status } from "../../ui";
import { useLoan, canAct, RoleNote, fmtBps } from "../LoanDetail";

/** Base (floor) rate for this loan; negotiation and offers below it are refused by the server. */
function useFloor(loanId: string) {
  const [floor, setFloor] = useState<any>(null);
  useEffect(() => { api(`/loans/${loanId}/pricing`).then(setFloor).catch(() => setFloor(null)); }, [loanId]);
  return floor;
}
function FloorNote({ floor }: { floor: any }) {
  if (!floor) return null;
  return (
    <div className="floor-note">
      Base rate <b>{fmtBps(floor.base_rate_bps)}</b> p.a.
      {floor.source === "product" ? <> · set on {floor.product_name}</> : <> · platform minimum</>}
      {floor.list_rate_bps != null && <> · list rate {fmtBps(floor.list_rate_bps)}</>}
      . Anything lower is invalid and won't be sent.
    </div>
  );
}

const REASONS_OK = ["Income verified; low model risk", "Documents consistent with application", "Acceptable debt service ratio"];
const REASONS_NO = ["Document figures do not match application", "Debt service ratio too high", "High model risk with weak history"];

export default function Terms() {
  const { loan, wf, role, act } = useLoan();
  const floor = useFloor(loan.loan_id);
  const [reason, setReason] = useState("");
  const [rate, setRate] = useState("11.5");
  const [tenure, setTenure] = useState(String(loan.tenure_months));
  const [conds, setConds] = useState("Monthly EMI via auto-debit\nInsurance cover on principal");
  const isLender = role === "lender";
  const flagged = loan.documents.filter((d: any) => d.analysis_status && d.analysis_status !== "VALID");
  const proposed = wf.offers.find((o: any) => o.status === "PROPOSED");
  const accepted = wf.offers.find((o: any) => o.status === "ACCEPTED");
  const decided = ["APPROVED", "REJECTED", "ACTIVE", "CLOSED"].includes(loan.status) || !!loan.decision_reason && loan.status !== "UNDER_REVIEW";

  async function decide(decision: "APPROVED" | "REJECTED") {
    if (reason.trim().length < 3) throw new Error("A reason of at least 3 characters is required.");
    await act(decision === "APPROVED" ? "Approval" : "Rejection",
      () => api(`/loans/${loan.loan_id}/decision`, { body: { decision, reason: reason.trim() } }),
      { success: decision === "APPROVED" ? "Loan approved and recorded on-chain" : "Loan rejected and recorded on-chain" });
    setReason("");
  }
  async function offer() {
    const r = Number(rate), t = Number(tenure);
    if (!(r >= 0 && r <= 100)) throw new Error("Rate must be between 0 and 100%.");
    if (floor && Math.round(r * 100) < floor.base_rate_bps) throw new Error(`Offer rate is below the base rate of ${fmtBps(floor.base_rate_bps)}. Not sent.`);
    if (!Number.isInteger(t) || t < 1 || t > 360) throw new Error("Tenure must be 1–360 whole months.");
    await act("Offer", () => api(`/loans/${loan.loan_id}/offers`, {
      body: { approved_amount: loan.requested_amount, interest_rate_bps: Math.round(r * 100), tenure_months: t, conditions: conds.split("\n").map((s) => s.trim()).filter(Boolean) },
    }), { success: "Offer published to the borrower" });
  }

  return (
    <div className="grid-2">
      <div className="stack">
        <Card title="Lender decision" icon={<Gavel size={18} />} sub="Approve or reject with a recorded reason · writes approve()/reject on Lending.sol">
          {flagged.length > 0 && (
            <div className="hint-box warn"><AlertTriangle size={14} /> GenAI flagged {flagged.length} document{flagged.length > 1 ? "s" : ""}: {flagged.map((d: any) => `${d.filename} (${d.analysis_status})`).join(", ")}. Review before approving.</div>
          )}
          {loan.risk && <p className="muted">Model says <span className={"pill " + loan.risk.risk_category.toLowerCase()}>{loan.risk.risk_category}</span> risk ({Number(loan.risk.risk_score).toFixed(2)}).</p>}
          {decided ? (
            <div className={"decision-stamp " + (loan.status === "REJECTED" ? "bad" : "ok")}>
              {loan.status === "REJECTED" ? <X /> : <Check />}
              <div><b>{loan.status === "REJECTED" ? "Rejected" : "Approved"}</b><p>“{loan.decision_reason}”</p></div>
            </div>
          ) : !isLender ? <RoleNote roles={["lender"]} /> : !loan.risk ? (
            <p className="hint-box">Run the AI risk assessment first — the contract only accepts a decision after the loan is Assessed.</p>
          ) : (
            <>
              <Field label="Reason (required, shown to the borrower and auditors)">
                <textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Income verified against payroll record; low model risk" />
              </Field>
              <div className="chips">
                {REASONS_OK.map((r) => <button key={r} className="chip ok" onClick={() => setReason(r)}>{r}</button>)}
                {REASONS_NO.map((r) => <button key={r} className="chip bad" onClick={() => setReason(r)}>{r}</button>)}
              </div>
              <div className="row-actions">
                <Btn variant="ok" onClick={() => decide("APPROVED")}><Check size={16} /> Approve</Btn>
                <Btn variant="danger" onClick={() => decide("REJECTED")}><X size={16} /> Reject</Btn>
              </div>
            </>
          )}
        </Card>

        <Card title="Loan offer" icon={<FileSignature size={18} />} sub="Conditional agreement the borrower accepts on-chain">
          {isLender && loan.status === "APPROVED" && !accepted && (
            <>
              <div className="form-grid">
                <Field label="Principal" hint="Fixed to the on-chain application amount"><input value={inr(loan.requested_amount)} disabled /></Field>
                <Field label="Interest rate (% p.a.)"><input value={rate} onChange={(e) => setRate(e.target.value)} inputMode="decimal" /></Field>
                <Field label="Tenure (months)"><input value={tenure} onChange={(e) => setTenure(e.target.value)} inputMode="numeric" /></Field>
              </div>
              <Field label="Conditions (one per line)"><textarea rows={3} value={conds} onChange={(e) => setConds(e.target.value)} /></Field>
              <Btn onClick={offer}><Send size={15} /> {proposed ? "Replace offer" : "Publish offer"}</Btn>
            </>
          )}
          {!isLender && loan.status === "APPROVED" && !wf.offers.length && <p className="muted">Waiting for the lender to publish terms.</p>}
          {wf.offers.length === 0 ? (loan.status !== "APPROVED" && <Empty>No offers yet. Offers appear after approval.</Empty>) : (
            <div className="offers">
              {wf.offers.map((o: any) => (
                <div key={o.offer_id} className={"offer " + o.status.toLowerCase()}>
                  <div className="offer-top"><b>{inr(o.approved_amount)}</b><Status value={o.status} /></div>
                  <div className="offer-terms"><span>{fmtBps(o.interest_rate_bps)} p.a.</span><span>{o.tenure_months} months</span><span>{o.offer_id}</span></div>
                  {o.conditions.length > 0 && <ul>{o.conditions.map((c: string) => <li key={c}>{c}</li>)}</ul>}
                  <small className="muted">by {o.created_by} · {when(o.created_at)}</small>
                </div>
              ))}
            </div>
          )}
          {role === "borrower" && loan.status === "APPROVED" && !accepted && (
            <div className="row-actions">
              <Btn variant="ok" onClick={() => act("Accept terms", () => api(`/loans/${loan.loan_id}/accept`, { method: "POST" }), { success: "Terms accepted on-chain" })}>
                <Handshake size={16} /> {proposed ? "Accept this offer" : "Accept approved terms"}
              </Btn>
            </div>
          )}
        </Card>
      </div>
      <Negotiation />
    </div>
  );
}

function Negotiation() {
  const { loan, wf, role, me, act } = useLoan();
  const floor = useFloor(loan.loan_id);
  const [rate, setRate] = useState("");
  const [tenure, setTenure] = useState("");
  const [msg, setMsg] = useState("");
  const [reply, setReply] = useState<Record<string, string>>({});
  const party = canAct(role, "borrower", "lender");
  const closed = ["REJECTED", "ACTIVE", "CLOSED"].includes(loan.status);
  const rateBps = rate.trim() ? Math.round(Number(rate) * 100) : null;
  const rateErr = rate.trim() && !(Number(rate) >= 0 && Number(rate) <= 100) ? "Rate must be between 0 and 100%."
    : rateBps != null && floor && rateBps < floor.base_rate_bps ? `Below the base rate of ${fmtBps(floor.base_rate_bps)}: this proposal is invalid and won't be sent.` : "";

  async function send() {
    if (msg.trim().length < 3) throw new Error("Add a message (3+ characters).");
    if (rateErr) throw new Error(rateErr);
    const body: any = { message: msg.trim() };
    if (rate) body.proposed_rate_bps = Math.round(Number(rate) * 100);
    if (tenure) body.proposed_tenure_months = Number(tenure);
    await act("Counter-proposal", () => api(`/loans/${loan.loan_id}/negotiations`, { body }), { success: "Counter-proposal sent" });
    setMsg(""); setRate(""); setTenure("");
  }
  async function respond(id: string, action: string) {
    const m = (reply[id] || "").trim() || { ACCEPT: "Agreed", REJECT: "Declined", COUNTER: "Let's discuss" }[action]!;
    await act("Response", () => api(`/loans/${loan.loan_id}/negotiations/respond`, { body: { negotiation_id: id, action, message: m } }), { success: `Counter-proposal ${action.toLowerCase()}ed` });
  }

  return (
    <Card title="Negotiation" icon={<MessagesSquare size={18} />} sub="Human-in-the-loop counter-proposals between borrower and lender">
      {party && !closed ? (
        <div className="neg-form">
          <div className="form-grid">
            <Field label="Proposed rate (% p.a.)" error={rateErr || undefined}><input value={rate} onChange={(e) => setRate(e.target.value)} placeholder="optional" inputMode="decimal" /></Field>
            <Field label="Proposed tenure (months)"><input value={tenure} onChange={(e) => setTenure(e.target.value)} placeholder="optional" inputMode="numeric" /></Field>
          </div>
          <Field label="Message"><textarea rows={2} value={msg} onChange={(e) => setMsg(e.target.value)} placeholder="e.g. Could we do a slightly lower rate over 18 months?" /></Field>
          <FloorNote floor={floor} />
          <Btn variant="violet" onClick={send} disabled={!!rateErr}><Send size={15} /> Send counter-proposal</Btn>
        </div>
      ) : !party ? <RoleNote roles={["borrower", "lender"]} /> : <p className="muted">Negotiation is closed for a {loan.status.toLowerCase()} loan.</p>}
      <div className="thread">
        {wf.negotiations.length === 0 && <Empty>No counter-proposals yet.</Empty>}
        {wf.negotiations.map((n: any) => {
          const mine = n.proposer_id === me.user_id;
          return (
            <div key={n.negotiation_id} className={"bubble " + (n.proposer_id.startsWith("borrower") ? "left" : "right")}>
              <div className="bubble-head"><b>{n.proposer_id}</b><Status value={n.status} /></div>
              <p>{n.message}</p>
              <div className="offer-terms">
                {n.proposed_rate_bps != null && <span>{fmtBps(n.proposed_rate_bps)}</span>}
                {n.proposed_tenure_months != null && <span>{n.proposed_tenure_months} months</span>}
                {n.proposed_amount && <span>{inr(n.proposed_amount)}</span>}
              </div>
              <small className="muted">{when(n.created_at)}</small>
              {n.status === "OPEN" && party && !mine && (
                <div className="respond">
                  <input placeholder="Reply (optional)" value={reply[n.negotiation_id] || ""} onChange={(e) => setReply((r) => ({ ...r, [n.negotiation_id]: e.target.value }))} />
                  <Btn small variant="ok" disabled={!!floor && n.proposed_rate_bps != null && n.proposed_rate_bps < floor.base_rate_bps} title="Can't accept a rate below the base rate" onClick={() => respond(n.negotiation_id, "ACCEPT")}>Accept</Btn>
                  <Btn small variant="ghost" onClick={() => respond(n.negotiation_id, "COUNTER")}>Counter</Btn>
                  <Btn small variant="danger" onClick={() => respond(n.negotiation_id, "REJECT")}>Reject</Btn>
                </div>
              )}
              {n.status === "OPEN" && mine && <small className="muted">Waiting for the other party · {humanize("open")}</small>}
            </div>
          );
        })}
      </div>
      {wf.negotiations.some((n: any) => n.status === "ACCEPTED") && role === "lender" && loan.status === "APPROVED" && (
        <p className="hint-box">A counter-proposal was accepted — publish a replacement offer with the agreed rate and tenure on the left.</p>
      )}
    </Card>
  );
}
