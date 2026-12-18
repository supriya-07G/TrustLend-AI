import { createContext, useContext, useEffect, useMemo, useState } from "react";
import {
  ArrowLeft, RefreshCw, FileText, Brain, Gavel, ShieldCheck, Wallet, Scale, Link2, BadgeCheck, LayoutGrid, Check, Blocks, X,
} from "lucide-react";
import { api, ApiError, inr, when, humanize, Role } from "../api";
import { useSession, navigate } from "../app";
import { Btn, Card, KV, Outcome, OutcomePanel, Spinner, Status, useToast, Empty } from "../ui";
import { CountUp, MineFlash } from "../fx";
import { STEPS, progressOf } from "./lifecycle";
import Documents from "./loan/Documents";
import Risk from "./loan/Risk";
import Terms from "./loan/Terms";
import Escrow from "./loan/Escrow";
import Review from "./loan/Review";
import Audit from "./loan/Audit";
import Passport from "./loan/Passport";

export interface LoanCtxValue {
  loan: any;
  wf: any;
  events: any[];
  role: Role;
  me: any;
  reload: () => Promise<void>;
  act: (label: string, fn: () => Promise<any>, opts?: { success?: string; failTitle?: string }) => Promise<any>;
  go: (tab: string) => void;
}
const LoanCtx = createContext<LoanCtxValue | null>(null);
export const useLoan = () => useContext(LoanCtx)!;

const TABS = [
  { key: "overview", label: "Overview", icon: <LayoutGrid size={16} /> },
  { key: "documents", label: "Documents & GenAI", icon: <FileText size={16} /> },
  { key: "risk", label: "AI risk", icon: <Brain size={16} /> },
  { key: "terms", label: "Decision & terms", icon: <Gavel size={16} /> },
  { key: "escrow", label: "Authorisation & escrow", icon: <ShieldCheck size={16} /> },
  { key: "repay", label: "Repayments", icon: <Wallet size={16} /> },
  { key: "review", label: "Disputes & review", icon: <Scale size={16} /> },
  { key: "audit", label: "Audit chain", icon: <Link2 size={16} /> },
  { key: "passport", label: "Trust passport", icon: <BadgeCheck size={16} /> },
];

export default function LoanDetail({ loanId }: { loanId: string }) {
  const { session } = useSession();
  const role = session.persona.role;
  const me = session.identity;
  const [loan, setLoan] = useState<any>(null);
  const [wf, setWf] = useState<any>(null);
  const [events, setEvents] = useState<any[]>([]);
  const [err, setErr] = useState<ApiError | null>(null);
  const [tab, setTab] = useState(() => sessionStorage.getItem("tl.tab." + loanId) || "overview");
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [mined, setMined] = useState(false);
  const toast = useToast();

  async function reload() {
    try {
      const [l, w, e] = await Promise.all([
        api(`/loans/${loanId}`), api(`/loans/${loanId}/workflow`), api(`/loans/${loanId}/events`),
      ]);
      setLoan(l);
      setWf(w);
      setEvents(e);
      setErr(null);
    } catch (e: any) {
      setErr(e);
    }
  }
  useEffect(() => {
    reload();
  }, [loanId]);
  const go = (t: string) => {
    setTab(t);
    try { sessionStorage.setItem("tl.tab." + loanId, t); } catch {}
  };

  async function act(label: string, fn: () => Promise<any>, opts: { success?: string; failTitle?: string } = {}) {
    const before = new Set(events.map((e) => e.event_id));
    try {
      const res = await fn();
      const chain = res && typeof res === "object" && "transaction_hash" in res;
      if (chain && res.success === false) {
        setOutcome({ ok: false, title: `${label} rejected by the contract`, detail: res.message, tx: res.transaction_hash, contract: res.contract_address });
        toast({ kind: "err", title: `${label} rejected`, body: res.message });
      } else {
        const fresh: any[] = await api(`/loans/${loanId}/events`).catch(() => []);
        const added = fresh.filter((e) => !before.has(e.event_id));
        const tx = (chain && res.transaction_hash) || added.map((e) => e.chain_tx_hash).filter(Boolean).pop() || null;
        setOutcome({
          ok: true,
          title: opts.success || `${label} succeeded`,
          detail: chain ? res.message : undefined,
          tx: tx || undefined,
          block: chain ? res.block_number : undefined,
          contract: chain ? res.contract_address : undefined,
        });
        if (tx) {
          setMined(true);
          setTimeout(() => setMined(false), 1600);
          toast({ kind: "chain", title: opts.success || label, body: "Confirmed on the local Hardhat chain", tx, block: chain ? res.block_number : undefined });
        } else toast({ kind: "ok", title: opts.success || `${label} succeeded` });
      }
      await reload();
      return res;
    } catch (e: any) {
      const status = e instanceof ApiError ? e.status : undefined;
      setOutcome({ ok: false, title: opts.failTitle || `${label} was blocked`, detail: e.message, status });
      toast({ kind: "err", title: status ? `${label} blocked · HTTP ${status}` : `${label} failed`, body: e.message });
      await reload();
      return null;
    }
  }

  if (err)
    return (
      <div className="page">
        <button className="link back" onClick={() => navigate("/")}><ArrowLeft size={16} /> Back</button>
        <Card title={err.status === 403 ? "Access denied by the server" : "Could not load this loan"} icon={<X size={18} />}>
          <Empty>
            <b>HTTP {err.status}</b> · {err.message}
            {err.status === 403 && <><br />The API enforces ownership and institution scope. This persona is not allowed to read this loan.</>}
          </Empty>
        </Card>
      </div>
    );
  if (!loan || !wf) return <div className="page"><Spinner label="Loading loan, workflow and audit chain…" /></div>;

  const ctx: LoanCtxValue = { loan, wf, events, role, me, reload, act, go };
  return (
    <LoanCtx.Provider value={ctx}>
      <div className="page">
        <MineFlash active={mined} />
        <button className="link back" onClick={() => navigate("/")}><ArrowLeft size={16} /> All applications</button>
        <header className="loan-head">
          <div>
            <div className="eyebrow">{loan.loan_id} · borrower {loan.borrower_id} · {loan.issuing_institution_id}</div>
            <h1>{humanize(loan.purpose)} <span className="amt">{inr(loan.requested_amount)}</span></h1>
            <div className="head-meta">
              <Status value={loan.stage} />
              <span className="muted">internal state <code>{loan.internal_state}</code></span>
              <span className="muted">applied {when(loan.created_at)}</span>
            </div>
          </div>
          <Btn variant="ghost" onClick={reload}><RefreshCw size={15} /> Refresh</Btn>
        </header>

        <Stepper />
        <NextStep />
        <OutcomePanel outcome={outcome} onClose={() => setOutcome(null)} />

        <nav className="tabs" role="tablist">
          {TABS.map((t) => (
            <button key={t.key} role="tab" aria-selected={tab === t.key} className={tab === t.key ? "on" : ""} onClick={() => go(t.key)}>
              {t.icon} <span>{t.label}</span>
            </button>
          ))}
        </nav>
        <div className="tab-body" key={tab}>
          {tab === "overview" && <Overview />}
          {tab === "documents" && <Documents />}
          {tab === "risk" && <Risk />}
          {tab === "terms" && <Terms />}
          {tab === "escrow" && <Escrow />}
          {tab === "repay" && <Escrow repayOnly />}
          {tab === "review" && <Review />}
          {tab === "audit" && <Audit />}
          {tab === "passport" && <Passport />}
        </div>
      </div>
    </LoanCtx.Provider>
  );
}

function Stepper() {
  const { loan, events } = useLoan();
  const p = progressOf(loan);
  const txByType: Record<string, string> = {};
  for (const e of events) if (e.chain_tx_hash) txByType[e.event_type] = e.chain_tx_hash;
  if (loan.status === "CLOSED") {
    const last = [...events].reverse().find((e) => e.event_type === "RepaymentRecorded");
    if (last?.chain_tx_hash) txByType.Closed = last.chain_tx_hash;
  }
  return (
    <div className={"stepper " + (p.rejected ? "rejected" : "")}>
      <div className="stepper-rail"><i style={{ width: `${(Math.max(0, p.done - 1) / (STEPS.length - 1)) * 100}%` }} /></div>
      {STEPS.map((s, i) => {
        const done = i < p.done, current = i === p.done && !p.rejected && loan.status !== "CLOSED";
        return (
          <div key={s.key} className={"step " + (done ? "done" : current ? "current" : "")} style={{ animationDelay: i * 60 + "ms" }}>
            <span className="node">{done ? <Check size={14} /> : i + 1}</span>
            <b>{s.label}</b>
            <small>{s.who}</small>
            {done && txByType[s.key] && <span className="onchain" title={txByType[s.key]}><Blocks size={11} /> on-chain</span>}
          </div>
        );
      })}
    </div>
  );
}

/** Tells every persona what happens next and who must act; shows the shortcut when it's them. */
function NextStep() {
  const { loan, wf, role, me, go } = useLoan();
  const accepted = wf.offers.find((o: any) => o.status === "ACCEPTED");
  const proposed = wf.offers.find((o: any) => o.status === "PROPOSED");
  const approvedAuth = wf.proposals.find((p: any) => p.status === "APPROVED");
  const pendingAuth = wf.proposals.find((p: any) => p.status === "PENDING");
  const openDispute = wf.disputes.find((d: any) => d.status === "OPEN");
  const escrowOk = Number(wf.escrow_balance) >= Number(accepted?.approved_amount ?? loan.requested_amount);
  const isLender = role === "lender";
  const isMaker = isLender && (me.user_id !== pendingAuth?.maker_id);

  let who = "", what = "", tab = "", mine = false;
  if (loan.status === "REJECTED") { who = "—"; what = `Declined: “${loan.decision_reason}”. The contract records the rejection; no funds can move.`; tab = "audit"; }
  else if (loan.status === "DISPUTED") {
    who = "Reviewer (lender, auditor or admin)";
    what = loan.internal_state === "WITHDRAWAL_REVIEW" ? `Withdrawal requested: “${loan.decision_reason}”. Escrow stays locked.` : `Dispute open${openDispute ? `: “${openDispute.reason}”` : ""}. Escrow stays locked until a human resolves it.`;
    tab = "review"; mine = role !== "borrower";
  }
  else if (loan.status === "CLOSED") { who = "Auditor"; what = "Loan fully repaid. Verify the hash-linked history and on-chain receipts."; tab = "audit"; mine = role === "auditor"; }
  else if (loan.status === "ACTIVE") { who = "Borrower"; what = `Funds released. Outstanding ${inr(loan.outstanding_balance)} — make a repayment.`; tab = "repay"; mine = role === "borrower"; }
  else if (!loan.documents.length) { who = "Borrower"; what = "Upload a supporting PDF. It is pinned to IPFS and the contract needs this document reference before assessment."; tab = "documents"; mine = role === "borrower"; }
  else if (!loan.risk) { who = "Borrower or lender"; what = "Run the explainable AI risk assessment on the trained XGBoost model."; tab = "risk"; mine = role !== "auditor"; }
  else if (loan.status === "SUBMITTED" || loan.status === "UNDER_REVIEW") { who = "Lender"; what = "Review the AI risk result and GenAI document evidence, then approve or reject with a reason."; tab = "terms"; mine = isLender; }
  else if (loan.status === "APPROVED" && !accepted && !proposed) { who = "Lender"; what = "Approved. Publish the loan offer (rate, tenure, conditions) for the borrower."; tab = "terms"; mine = isLender; }
  else if (loan.status === "APPROVED" && !accepted && proposed) { who = "Borrower"; what = `Offer at ${(proposed.interest_rate_bps / 100).toFixed(2)}% for ${proposed.tenure_months} months is waiting. Accept on-chain or send a counter-proposal.`; tab = "terms"; mine = role === "borrower"; }
  else if (accepted && !approvedAuth && !pendingAuth) { who = "Lender (maker)"; what = "Terms accepted. A maker must propose the disbursement for independent authorisation."; tab = "escrow"; mine = isLender; }
  else if (accepted && !approvedAuth && pendingAuth) { who = "Lender (checker — a different officer)"; what = `Proposal ${pendingAuth.proposal_id} by ${pendingAuth.maker_id} awaits a checker.`; tab = "escrow"; mine = isLender && isMaker; }
  else if (approvedAuth && !escrowOk) { who = "Lender"; what = "Authorised. Fund the smart-contract escrow with the approved amount."; tab = "escrow"; mine = isLender; }
  else if (approvedAuth && escrowOk) { who = "Lender"; what = "All conditions pass. Release funds — the contract moves the loan to Active."; tab = "escrow"; mine = isLender; }

  return (
    <div className={"next-step " + (mine ? "mine" : "")}>
      <div className="pulse-dot" />
      <div>
        <small>{mine ? "Your move" : "Waiting on"} · {who}</small>
        <p>{what}</p>
      </div>
      {tab && <button className={"btn " + (mine ? "primary" : "ghost") + " sm"} onClick={() => go(tab)}>{mine ? "Do it now" : "Open"} →</button>}
    </div>
  );
}

function Overview() {
  const { loan, wf, go } = useLoan();
  const h = loan.repayment_history || {};
  const repaid = loan.status === "ACTIVE" || loan.status === "CLOSED" ? Number(loan.requested_amount) - Number(loan.outstanding_balance) : 0;
  const share = Math.round((repaid / Number(loan.requested_amount)) * 100) || 0;
  return (
    <div className="grid-3">
      <Card title="Application" icon={<FileText size={18} />}>
        <KV rows={[
          ["Requested", inr(loan.requested_amount)],
          ["Tenure", `${loan.tenure_months} months`],
          ["Monthly income", inr(loan.monthly_income)],
          ["Purpose", humanize(loan.purpose)],
          ["On-time / late payments", `${h.on_time_payments ?? "—"} / ${h.late_payments ?? "—"}`],
          ["Existing debt", inr(h.existing_debt)],
          ["Credit history", `${h.credit_history_months ?? "—"} months`],
        ]} />
      </Card>
      <Card title="Money flow" icon={<Wallet size={18} />} sub="Simulated test rupees on the local chain">
        <div className="money-flow">
          <div><small>Escrow funded</small><b><CountUp value={Number(wf.escrow_balance)} format={(n) => inr(Math.round(n))} /></b></div>
          <div><small>Repaid</small><b><CountUp value={repaid} format={(n) => inr(Math.round(n))} /></b></div>
          <div><small>Outstanding</small><b><CountUp value={Number(loan.status === "ACTIVE" || loan.status === "CLOSED" ? loan.outstanding_balance : 0)} format={(n) => inr(Math.round(n))} /></b></div>
        </div>
        <div className="meter big"><i className="ok" style={{ width: share + "%" }} /></div>
        <small className="muted">{share}% repaid · {wf.repayments.length} repayment{wf.repayments.length === 1 ? "" : "s"}</small>
      </Card>
      <Card title="Evidence at a glance" icon={<BadgeCheck size={18} />}>
        <KV rows={[
          ["AI risk", loan.risk ? <button className="link" onClick={() => go("risk")}><span className={"pill " + loan.risk.risk_category.toLowerCase()}>{loan.risk.risk_category}</span> {Number(loan.risk.risk_score).toFixed(2)}</button> : "Not yet assessed"],
          ["Documents on IPFS", <button className="link" onClick={() => go("documents")}>{loan.documents.length}</button>],
          ["GenAI validation", loan.documents.map((d: any) => d.analysis_status).filter(Boolean).join(", ") || "—"],
          ["Lender decision", loan.decision_reason ? `“${loan.decision_reason}”` : "Pending"],
          ["Offer", wf.offers[0] ? `${humanize(wf.offers[0].status)} · ${(wf.offers[0].interest_rate_bps / 100).toFixed(2)}%` : "—"],
          ["Maker-checker", wf.proposals[0] ? humanize(wf.proposals[0].status) : "—"],
          ["Audit events", <button className="link" onClick={() => go("audit")}>{loan.events.length} hash-linked</button>],
        ]} />
      </Card>
    </div>
  );
}

export function canAct(role: Role, ...roles: Role[]) {
  return roles.includes(role);
}
export function RoleNote({ roles }: { roles: string[] }) {
  return <p className="role-note">Only {roles.join(" / ")} can do this. Switch persona to act — the server enforces it either way.</p>;
}
export const fmtBps = (b: number) => (b / 100).toFixed(2) + "%";
export { useMemo };
