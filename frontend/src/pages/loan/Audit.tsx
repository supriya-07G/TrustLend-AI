import { useState } from "react";
import { Link2, ShieldCheck, ShieldAlert, Search, Blocks, Bug, Download } from "lucide-react";
import { api, when, short } from "../../api";
import { Btn, Card, Hash, useToast } from "../../ui";
import { useLoan } from "../LoanDetail";
import { EVENT_LABEL } from "../lifecycle";

export default function Audit() {
  const { loan, events } = useLoan();
  const [result, setResult] = useState<any>(null);
  const [mode, setMode] = useState<"verify" | "tamper" | null>(null);
  const [revealed, setRevealed] = useState(0);
  const [recon, setRecon] = useState<Record<string, any>>({});
  const toast = useToast();

  async function run(tamper: boolean) {
    setResult(null);
    setRevealed(0);
    setMode(tamper ? "tamper" : "verify");
    const r = await api(`/loans/${loan.loan_id}/verify${tamper ? "?tamper=1" : ""}`);
    setResult(r);
    for (let i = 1; i <= r.checks.length; i++) {
      await new Promise((res) => setTimeout(res, 170));
      setRevealed(i);
    }
    toast(r.verified
      ? { kind: "ok", title: "History verified", body: `${r.event_count} events: every SHA-256 recomputes and every link holds.` }
      : { kind: "err", title: tamper ? "Tampering detected in the altered copy" : "History mismatch", body: r.reason });
  }
  async function reconcile(tx: string) {
    const r = await api(`/loans/${loan.loan_id}/reconcile/${tx}`);
    setRecon((m) => ({ ...m, [tx]: r }));
  }
  async function reconcileAll() {
    for (const e of events) if (e.chain_tx_hash) await reconcile(e.chain_tx_hash);
  }
  function exportJson() {
    const blob = new Blob([JSON.stringify({ loan_id: loan.loan_id, exported_at: new Date().toISOString(), events, verification: result }, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${loan.loan_id}_audit.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  const checkFor = (id: string, i: number) => (result && i < revealed ? result.checks.find((c: any) => c.event_id === id) : null);
  const onChain = events.filter((e) => e.chain_tx_hash).length;

  return (
    <div className="stack">
      <Card title="Hash-linked audit chain" icon={<Link2 size={18} />}
        sub={`${events.length} events · ${onChain} anchored on the local Hardhat chain · append-only`}
        actions={<>
          <Btn variant="ok" onClick={() => run(false)}><ShieldCheck size={15} /> Verify history</Btn>
          <Btn variant="danger" onClick={() => run(true)}><Bug size={15} /> Tamper test</Btn>
          <Btn variant="ghost" onClick={reconcileAll}><Search size={15} /> Reconcile all tx</Btn>
          <Btn variant="ghost" onClick={exportJson}><Download size={15} /> Export</Btn>
        </>}>
        {result && (
          <div className={"verdict " + (result.verified ? "ok" : "bad")}>
            {result.verified ? <ShieldCheck /> : <ShieldAlert />}
            <div>
              <b>{result.verified ? "Intact" : mode === "tamper" ? "Tampering detected" : "Integrity failure"}</b>
              <p>{result.reason}</p>
              {result.simulation && (
                <small>
                  Test copy: changed <code>{result.simulation.altered_field}</code> of {result.simulation.altered_event_id} from
                  <code>{result.simulation.original_value}</code> to <code>{result.simulation.altered_value}</code>.
                  Stored history untouched — original still verifies: <b>{String(result.simulation.original_history_verified)}</b>.
                </small>
              )}
              {result.head_hash && <Hash value={result.head_hash} label="head" />}
            </div>
          </div>
        )}
        <div className="blockchain">
          {events.map((e, i) => {
            const c = checkFor(e.event_id, i);
            const bad = c && !(c.hash_ok && c.link_ok);
            const r = e.chain_tx_hash ? recon[e.chain_tx_hash] : null;
            return (
              <div key={e.event_id} className={"block " + (c ? (bad ? "bad" : "ok") : "")} style={{ animationDelay: i * 50 + "ms" }}>
                <div className="block-index">#{i}</div>
                <div className="block-body">
                  <div className="block-top">
                    <b>{EVENT_LABEL[e.event_type] || e.event_type}</b>
                    <small>{e.actor_id} · {when(e.timestamp)}</small>
                  </div>
                  <div className="block-hashes">
                    <span><em>prev</em><code>{short(e.previous_event_hash, 6)}</code></span>
                    <span><em>payload</em><code>{short(e.payload_hash, 6)}</code></span>
                    <span><em>hash</em><code>{short(e.event_hash, 6)}</code></span>
                  </div>
                  {c && bad && (
                    <div className="mismatch">
                      stored <code>{short(c.stored_hash, 8)}</code> ≠ recomputed <code>{short(c.recomputed_hash, 8)}</code>
                    </div>
                  )}
                  <div className="block-chain">
                    {e.chain_tx_hash ? (
                      <>
                        <Blocks size={13} /> <Hash value={e.chain_tx_hash} label="tx" n={8} />
                        <button className="link" onClick={() => reconcile(e.chain_tx_hash)}>check receipt</button>
                        {r && <span className={"pill " + (r.status === "CONFIRMED" ? "low" : "high")}>{r.status}{r.block_number != null && ` · block #${r.block_number}`}</span>}
                      </>
                    ) : <small className="muted">off-chain control event (hash-linked only)</small>}
                  </div>
                </div>
                {c && <span className={"seal " + (bad ? "bad" : "ok")}>{bad ? "ALTERED" : "OK"}</span>}
              </div>
            );
          })}
        </div>
      </Card>
    </div>
  );
}
