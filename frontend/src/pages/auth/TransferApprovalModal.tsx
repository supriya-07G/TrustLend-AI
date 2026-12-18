import { useEffect, useRef, useState } from "react";
import { ArrowRight, Landmark, Loader2, ShieldAlert } from "lucide-react";
import { OtpChallenge, TransferRequest, payoutApprovalStart, payoutApprovalVerify, setTransferHandler } from "../../api";
import OtpStep from "./OtpStep";

/** Money leaving escrow: show amount and recipient, email the lender a single-use code, then retry. */
export default function TransferApprovalModal() {
  const [req, setReq] = useState<TransferRequest | null>(null);
  const [challenge, setChallenge] = useState<OtpChallenge | null>(null);
  const [error, setError] = useState<string | null>(null);
  const resolver = useRef<((ok: boolean) => void) | null>(null);

  async function start(r: TransferRequest) {
    setChallenge(null); setError(null);
    try { setChallenge(await payoutApprovalStart(r.loan_id)); } catch (e: any) { setError(e.message); }
  }
  useEffect(() => {
    setTransferHandler((r) => new Promise<boolean>((resolve) => { resolver.current = resolve; setReq(r); start(r); }));
    return () => setTransferHandler(null);
  }, []);
  function finish(ok: boolean) {
    setReq(null); setChallenge(null);
    resolver.current?.(ok); resolver.current = null;
  }
  if (!req) return null;
  return (
    <div className="modal-back stepup-back" role="dialog" aria-modal="true" aria-label="Approve escrow release">
      <div className="stepup-card">
        <div className="stepup-badge"><Landmark size={20} /></div>
        <div className="transfer-box">
          <small>Releasing from escrow</small>
          <b className="transfer-amt">₹{req.amount_display}</b>
          <div className="transfer-to"><ArrowRight size={14} /> <span><b>{req.to.name}</b>{req.to.business && <small>{req.to.business}</small>}</span></div>
          <small className="muted">Loan <code>{req.loan_id}</code></small>
        </div>
        {!challenge && !error && <p className="muted stepup-wait"><Loader2 className="spin" size={16} /> Emailing you an approval code…</p>}
        {error && (
          <>
            <div className="auth-error"><ShieldAlert size={16} /><div>{error}</div></div>
            <div className="row-actions">
              <button className="btn ghost" onClick={() => finish(false)}>Cancel</button>
              <button className="btn" onClick={() => start(req)}>Try again</button>
            </div>
          </>
        )}
        {challenge && (
          <OtpStep key={challenge.challenge_id} challenge={challenge}
            title="Approve this transfer"
            intro={<>We emailed you a code showing this amount and recipient. It works once, only for this transfer.</>}
            backLabel="Cancel" actionLabel="Approve and release" doneLabel="Approved · releasing funds"
            verify={async (cid, code) => { await payoutApprovalVerify(req.loan_id, cid, code); setTimeout(() => finish(true), 500); }}
            onRestart={(msg) => (msg ? (setError(msg), setChallenge(null)) : finish(false))} />
        )}
      </div>
    </div>
  );
}
