// Loan lifecycle model shared by the dashboard and the loan workspace.
// Mirrors the Lending.sol stage machine plus the off-chain controls (maker-checker, GenAI review).

export const STEPS = [
  { key: "LoanSubmitted", label: "Applied", who: "Borrower", chain: true },
  { key: "DocumentUploaded", label: "Docs on IPFS", who: "Borrower", chain: true },
  { key: "RiskAssessed", label: "AI risk scored", who: "ML model", chain: true },
  { key: "LenderDecided", label: "Lender decision", who: "Lender", chain: true },
  { key: "OfferAccepted", label: "Terms accepted", who: "Borrower", chain: true },
  { key: "CheckerReviewed", label: "Maker-checker", who: "Checker", chain: false },
  { key: "EscrowFunded", label: "Escrow funded", who: "Lender", chain: true },
  { key: "LoanDisbursed", label: "Disbursed", who: "Contract", chain: true },
  { key: "Closed", label: "Repaid & closed", who: "Borrower", chain: true },
];

export function progressOf(loan: any) {
  const types = new Set((loan.events || []).map((e: any) => e.event_type));
  if (loan.status === "CLOSED") types.add("Closed");
  let done = 0;
  for (const s of STEPS) {
    if (types.has(s.key)) done = STEPS.indexOf(s) + 1;
  }
  const rejected = loan.status === "REJECTED";
  const pct = Math.round((done / STEPS.length) * 100);
  const next = STEPS[done];
  const label = rejected
    ? "Declined by lender"
    : loan.status === "DISPUTED"
      ? "On hold · human review"
      : loan.status === "CLOSED"
        ? "Fully repaid"
        : loan.status === "ACTIVE"
          ? "Repaying"
          : next
            ? `Next: ${next.label}`
            : "Complete";
  return { done, pct, label, rejected, types };
}

export const EVENT_LABEL: Record<string, string> = {
  LoanSubmitted: "Application submitted",
  DocumentUploaded: "Document pinned to IPFS",
  RiskAssessed: "AI risk assessment recorded",
  LenderDecided: "Lender decision recorded",
  OfferProposed: "Loan offer proposed",
  OfferAccepted: "Borrower accepted terms",
  MakerProposed: "Maker proposed authorisation",
  CheckerReviewed: "Checker reviewed proposal",
  ParticipationAllocated: "Credit share allocated",
  EscrowFunded: "Escrow funded on-chain",
  LoanDisbursed: "Funds released by contract",
  RepaymentRecorded: "Repayment recorded",
  DisputeOpened: "Dispute opened",
  DisputeResolved: "Dispute resolved",
  NegotiationProposed: "Counter-proposal sent",
  NegotiationResponded: "Counter-proposal answered",
  WithdrawalRequested: "Withdrawal requested",
  AdvisoryRecorded: "Advisory filed",
};
