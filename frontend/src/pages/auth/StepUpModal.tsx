import { useEffect, useRef, useState } from "react";
import { Loader2, LockKeyhole, ShieldAlert } from "lucide-react";
import { OtpChallenge, setStepUpHandler, stepUpStart, stepUpVerify } from "../../api";
import OtpStep from "./OtpStep";

/**
 * Listens for 428 step_up_required from any API call. Emails a code, asks for it in a modal,
 * and resolves the waiting call so it is retried automatically. One code opens a window
 * (10 min by default) for all money actions in this session.
 */
export default function StepUpModal({ onGranted }: { onGranted: (expiresIn: number) => void }) {
  const [open, setOpen] = useState(false);
  const [challenge, setChallenge] = useState<OtpChallenge | null>(null);
  const [error, setError] = useState<string | null>(null);
  const resolver = useRef<((ok: boolean) => void) | null>(null);

  async function start() {
    setChallenge(null); setError(null);
    try { setChallenge(await stepUpStart()); }
    catch (e: any) { setError(e.message); }
  }

  useEffect(() => {
    setStepUpHandler(() => new Promise<boolean>((resolve) => {
      resolver.current = resolve;
      setOpen(true);
      start();
    }));
    return () => setStepUpHandler(null);
  }, []);

  function finish(ok: boolean) {
    setOpen(false);
    setChallenge(null);
    resolver.current?.(ok);
    resolver.current = null;
  }

  if (!open) return null;
  return (
    <div className="modal-back stepup-back" role="dialog" aria-modal="true" aria-label="Confirm money action">
      <div className="stepup-card">
        <div className="stepup-badge"><LockKeyhole size={20} /></div>
        {!challenge && !error && <p className="muted stepup-wait"><Loader2 className="spin" size={16} /> Emailing you a confirmation code…</p>}
        {error && (
          <>
            <div className="auth-error"><ShieldAlert size={16} /><div>{error}</div></div>
            <div className="row-actions">
              <button className="btn ghost" onClick={() => finish(false)}>Cancel</button>
              <button className="btn" onClick={start}>Try again</button>
            </div>
          </>
        )}
        {challenge && (
          <OtpStep
            key={challenge.challenge_id}
            challenge={challenge}
            title="Confirm this money action"
            intro={<>Moving money needs a fresh check, even when you're signed in. One code unlocks escrow funding, disbursement, repayments and authorisations for 10 minutes.</>}
            backLabel="Cancel"
            actionLabel="Confirm and continue"
            doneLabel="Confirmed · continuing"
            verify={async (cid, code) => {
              const r = await stepUpVerify(cid, code);
              onGranted(r.expires_in);
              setTimeout(() => finish(true), 500);
            }}
            onRestart={(msg) => (msg ? (setError(msg), setChallenge(null)) : finish(false))}
          />
        )}
      </div>
    </div>
  );
}
