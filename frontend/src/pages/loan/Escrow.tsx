import { useState } from "react";
import { ShieldCheck, Users, Vault, Rocket, Check, X, Wallet, Receipt, Search, Send, Landmark } from "lucide-react";
import { api, inr, when, humanize } from "../../api";
import { Btn, Card, Empty, Field, Hash, Status } from "../../ui";
import { CountUp } from "../../fx";
import { useLoan, canAct, RoleNote } from "../LoanDetail";

export default function Escrow({ repayOnly }: { repayOnly?: boolean }) {
  return repayOnly ? <Repayments /> : (
    <div className="grid-2">
      <div className="stack">
        <Gates />
        <Release />
      </div>
      <div className="stack">
        <MakerChecker />
        <Participations />
      </div>
    </div>
  );
}

function useGates() {
  const { loan, wf } = useLoan();
  const accepted = wf.offers.find((o: any) => o.status === "ACCEPTED");
  const need = Number(accepted?.approved_amount ?? loan.requested_amount);
  return [
    { label: "Genuine AI risk assessment completed", ok: !!loan.risk },
    { label: "Borrower accepted an approved offer", ok: !!accepted },
    { label: "Maker-checker authorisation approved", ok: wf.proposals.some((p: any) => p.status === "APPROVED") },
    { label: "No unresolved dispute", ok: !wf.disputes.some((d: any) => d.status === "OPEN") },
    { label: `Escrow ≥ approved amount (${inr(wf.escrow_balance)} / ${inr(need)})`, ok: Number(wf.escrow_balance) >= need },
  ];
}

function Gates() {
  const { loan } = useLoan();
  const gates = useGates();
  const passed = gates.filter((g) => g.ok).length;
  const released = loan.status === "ACTIVE" || loan.status === "CLOSED";
  return (
    <Card title="Release conditions" icon={<ShieldCheck size={18} />} sub="Checked by the backend and the contract before any funds move">
      <ul className="gates">
        {gates.map((g, i) => (
          <li key={g.label} className={g.ok ? "ok" : "no"} style={{ animationDelay: i * 80 + "ms" }}>
            <span className="gate-icon">{g.ok ? <Check size={14} /> : <X size={14} />}</span>{g.label}
          </li>
        ))}
      </ul>
      <div className="meter big"><i className={passed === gates.length ? "ok" : "warn"} style={{ width: (passed / gates.length) * 100 + "%" }} /></div>
      <small className="muted">{released ? "Funds already released — loan is " + loan.status.toLowerCase() : `${passed} of ${gates.length} conditions pass`}</small>
    </Card>
  );
}

function Release() {
  const { loan, wf, role, act } = useLoan();
  const gates = useGates();
  const ready = gates.every((g) => g.ok);
  const isLender = role === "lender";
  const released = loan.status === "ACTIVE" || loan.status === "CLOSED";
  const accepted = wf.offers.find((o: any) => o.status === "ACCEPTED");
  const funded = Number(wf.escrow_balance) >= Number(accepted?.approved_amount ?? loan.requested_amount) && Number(wf.escrow_balance) > 0;
  return (
    <Card title="Smart-contract escrow" icon={<Vault size={18} />} sub="Lender funds escrow → contract releases to the borrower only when conditions pass">
      <div className={"vault " + (funded ? "funded" : "") + (released ? " released" : "")}>
        <div className="vault-coin" />
        <div>
          <small>Escrow balance</small>
          <b><CountUp value={Number(wf.escrow_balance)} format={(n) => inr(Math.round(n))} /></b>
          <small>{released ? "Released to borrower" : funded ? "Locked in escrow" : "Not funded"}</small>
        </div>
      </div>
      {!isLender ? <RoleNote roles={["lender"]} /> : released ? <p className="muted">Disbursed. Repayments now update the on-chain balance.</p> : (
        <div className="row-actions wrap">
          <Btn variant="violet" disabled={funded || !accepted} title={!accepted ? "Borrower must accept terms first" : ""}
            onClick={() => act("Escrow funding", () => api(`/loans/${loan.loan_id}/fund`, { method: "POST" }), { success: "Escrow funded on-chain" })}>
            <Landmark size={15} /> {funded ? "Escrow funded" : `Fund escrow (${inr(accepted?.approved_amount ?? loan.requested_amount)})`}
          </Btn>
          <Btn variant={ready ? "ok" : "danger"}
            onClick={() => act("Disbursement", () => api(`/loans/${loan.loan_id}/disburse`, { body: { idempotency_key: `disburse-${loan.loan_id}-${Date.now()}` } }), {
              success: "Funds released by the contract", failTitle: "Disbursement blocked by the safety gates",
            })}>
            <Rocket size={15} /> {ready ? "Release funds" : "Try release now (expect a block)"}
          </Btn>
        </div>
      )}
      {!ready && isLender && !released && <p className="muted small">Trying before every condition passes demonstrates the invalid path: the API refuses with HTTP 409 and the contract never moves funds.</p>}
    </Card>
  );
}

function MakerChecker() {
  const { loan, wf, role, me, act } = useLoan();
  const [type, setType] = useState("DISBURSEMENT");
  const [reason, setReason] = useState("All release conditions reviewed; ready to disburse");
  const [review, setReview] = useState<Record<string, string>>({});
  const isLender = role === "lender";
  const pending = wf.proposals.find((p: any) => p.status === "PENDING");

  async function propose() {
    if (reason.trim().length < 3) throw new Error("Reason needs 3+ characters.");
    await act("Maker proposal", () => api(`/loans/${loan.loan_id}/authorization/propose`, {
      body: { action_type: type, reason: reason.trim(), payload: { amount: String(loan.requested_amount), loan_id: loan.loan_id } },
    }), { success: "Proposal sealed with SHA-256 and sent to checker" });
  }
  async function decide(p: any, decision: string) {
    const r = (review[p.proposal_id] || "").trim() || { APPROVED: "Independently verified evidence and terms", REJECTED: "Evidence insufficient", RETURNED: "Please revise and resubmit" }[decision]!;
    await act("Checker review", () => api(`/loans/${loan.loan_id}/authorization/review`, { body: { proposal_id: p.proposal_id, decision, reason: r } }), {
      success: `Proposal ${decision.toLowerCase()} by checker`, failTitle: "Checker review refused",
    });
  }

  return (
    <Card title="Maker-checker authorisation" icon={<Users size={18} />} sub="Two different officers: one proposes, another authorises">
      {!isLender ? <RoleNote roles={["lender"]} /> : ["ACTIVE", "CLOSED", "REJECTED"].includes(loan.status) ? (
        <p className="muted">No further authorisations needed for a {loan.status.toLowerCase()} loan.</p>
      ) : (
        <div className="neg-form">
          <div className="form-grid">
            <Field label="Action">
              <select value={type} onChange={(e) => setType(e.target.value)}>
                {["DISBURSEMENT", "LOAN_APPROVAL", "LOAN_REJECTION", "AMENDMENT", "REFUND"].map((t) => <option key={t}>{t}</option>)}
              </select>
            </Field>
            <Field label="Maker reason"><input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          </div>
          <Btn variant="violet" onClick={propose}><Send size={15} /> {pending ? "Replace pending proposal" : "Propose as maker"}</Btn>
        </div>
      )}
      <div className="proposals">
        {wf.proposals.length === 0 && <Empty>No proposals yet.</Empty>}
        {wf.proposals.map((p: any) => {
          const own = p.maker_id === me.user_id;
          return (
            <div key={p.proposal_id} className={"proposal " + p.status.toLowerCase()}>
              <div className="offer-top"><b>{humanize(p.action_type)}</b><Status value={p.status} /></div>
              <small>maker <b>{p.maker_id}</b>{p.checker_id && <> · checker <b>{p.checker_id}</b></>} · {when(p.created_at)}</small>
              <p>“{p.reason}”{p.checker_reason && <><br />Checker: “{p.checker_reason}”</>}</p>
              <Hash value={p.proposal_hash} label="proposal hash" />
              {p.status === "PENDING" && isLender && (
                <div className="respond">
                  <input placeholder={own ? "You made this — try anyway to see the block" : "Checker note (optional)"} value={review[p.proposal_id] || ""}
                    onChange={(e) => setReview((r) => ({ ...r, [p.proposal_id]: e.target.value }))} />
                  <Btn small variant="ok" onClick={() => decide(p, "APPROVED")}>Approve</Btn>
                  <Btn small variant="ghost" onClick={() => decide(p, "RETURNED")}>Return</Btn>
                  <Btn small variant="danger" onClick={() => decide(p, "REJECTED")}>Reject</Btn>
                </div>
              )}
              {p.status === "PENDING" && own && <small className="warn-text">You are the maker. Sign in as the checker (Rahul Iyer) to authorise — self-approval returns HTTP 403.</small>}
            </div>
          );
        })}
      </div>
    </Card>
  );
}

function Participations() {
  const { loan, wf, role, act } = useLoan();
  const [inst, setInst] = useState("bank_partner_1");
  const [share, setShare] = useState("30");
  const may = canAct(role, "lender", "admin");
  const total = wf.participations.reduce((n: number, p: any) => n + Number(p.share_percent), 0);
  return (
    <Card title="Co-lending credit shares" icon={<Users size={18} />} sub="Partner banks take a share; the server refuses totals above 100%">
      <div className="share-bar">
        {wf.participations.map((p: any, i: number) => (
          <i key={i} style={{ width: p.share_percent + "%" }} title={`${p.institution_id} ${p.share_percent}%`}><span>{p.institution_id} {Number(p.share_percent)}%</span></i>
        ))}
      </div>
      <small className="muted">{total.toFixed(2)}% allocated · {(100 - total).toFixed(2)}% retained by {loan.issuing_institution_id}</small>
      {!may ? <RoleNote roles={["lender", "admin"]} /> : (
        <div className="row-actions wrap end">
          <Field label="Institution">
            <select value={inst} onChange={(e) => setInst(e.target.value)}>
              <option value="bank_partner_1">bank_partner_1</option>
              <option value="bank_partner_2">bank_partner_2</option>
            </select>
          </Field>
          <Field label="Share %"><input value={share} onChange={(e) => setShare(e.target.value)} inputMode="decimal" /></Field>
          <Btn variant="ghost" onClick={() => {
            const n = Number(share);
            if (!(n > 0 && n <= 100)) throw new Error("Share must be between 0 and 100.");
            return act("Credit share", () => api(`/loans/${loan.loan_id}/participations`, { body: { institution_id: inst, share_percent: share } }), { success: `${inst} allocated ${share}%` });
          }}>Allocate</Btn>
        </div>
      )}
    </Card>
  );
}

function Repayments() {
  const { loan, wf, role, act } = useLoan();
  const outstanding = Number(loan.outstanding_balance);
  const emi = Math.max(1, Math.round(Number(loan.requested_amount) / loan.tenure_months));
  const [amount, setAmount] = useState(String(Math.min(emi, outstanding || emi)));
  const [recon, setRecon] = useState<Record<string, any>>({});
  const active = loan.status === "ACTIVE";
  const repaid = active || loan.status === "CLOSED" ? Number(loan.requested_amount) - outstanding : 0;
  const share = (repaid / Number(loan.requested_amount)) * 100;

  async function pay(v = amount) {
    const n = Number(v);
    if (!Number.isInteger(n) || n <= 0) throw new Error("Enter a whole-rupee amount above 0 (the contract stores whole test rupees).");
    await act("Repayment", () => api(`/loans/${loan.loan_id}/repayments`, { body: { amount: String(n) } }), { success: `Repayment of ${inr(n)} recorded on-chain`, failTitle: "Repayment refused" });
  }
  async function reconcile(tx: string) {
    const r = await api(`/loans/${loan.loan_id}/reconcile/${tx}`);
    setRecon((m) => ({ ...m, [tx]: r }));
  }

  return (
    <div className="grid-1-2">
      <Card title="Make a repayment" icon={<Wallet size={18} />} sub="Borrower pays → contract reduces the balance → lender receives">
        <div className="ring-wrap">
          <svg viewBox="0 0 120 120" className="ring">
            <circle cx="60" cy="60" r="50" className="gauge-track" />
            <circle cx="60" cy="60" r="50" className="gauge-fill" stroke="var(--ok)" strokeDasharray={314} strokeDashoffset={314 * (1 - share / 100)} />
          </svg>
          <div><b><CountUp value={share} format={(n) => n.toFixed(0) + "%"} /></b><small>repaid</small></div>
        </div>
        <div className="money-flow two">
          <div><small>Outstanding</small><b><CountUp value={active || loan.status === "CLOSED" ? outstanding : 0} format={(n) => inr(Math.round(n))} /></b></div>
          <div><small>Repaid</small><b><CountUp value={repaid} format={(n) => inr(Math.round(n))} /></b></div>
        </div>
        {role !== "borrower" ? <RoleNote roles={["borrower"]} /> : !active ? (
          <p className="muted">{loan.status === "CLOSED" ? "Fully repaid — the contract closed this loan." : "Repayments open once funds are disbursed (status ACTIVE)."}</p>
        ) : (
          <>
            <Field label="Amount (₹, whole rupees)"><input value={amount} onChange={(e) => setAmount(e.target.value)} inputMode="numeric" /></Field>
            <div className="chips">
              <button className="chip" onClick={() => setAmount(String(Math.min(emi, outstanding)))}>1 EMI · {inr(Math.min(emi, outstanding))}</button>
              <button className="chip" onClick={() => setAmount(String(Math.round(outstanding / 2)))}>Half · {inr(Math.round(outstanding / 2))}</button>
              <button className="chip ok" onClick={() => setAmount(String(outstanding))}>Pay off · {inr(outstanding)}</button>
            </div>
            <div className="row-actions wrap">
              <Btn variant="ok" onClick={() => pay()}><Receipt size={15} /> Pay {inr(Number(amount) || 0)}</Btn>
              <Btn variant="danger" onClick={() => pay(String(outstanding + 1000))}>Try overpaying (expect a block)</Btn>
            </div>
          </>
        )}
      </Card>
      <Card title="Repayment ledger" icon={<Receipt size={18} />} sub="Each payment is a transaction on the local chain">
        {wf.repayments.length === 0 ? <Empty icon={<Receipt />}>No repayments yet.</Empty> : (
          <div className="ledger">
            {wf.repayments.map((r: any) => (
              <div key={r.repayment_id} className="ledger-row">
                <div><b>{inr(r.amount)}</b><small>{r.repayment_id} · {when(r.created_at)}</small></div>
                <Hash value={r.chain_tx_hash} label="tx" />
                <Btn small variant="ghost" onClick={() => reconcile(r.chain_tx_hash)}><Search size={13} /> Check on-chain</Btn>
                {recon[r.chain_tx_hash] && (
                  <span className={"pill " + (recon[r.chain_tx_hash].status === "CONFIRMED" ? "low" : "high")}>
                    {recon[r.chain_tx_hash].status}{recon[r.chain_tx_hash].block_number != null && ` · block #${recon[r.chain_tx_hash].block_number}`}
                  </span>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
