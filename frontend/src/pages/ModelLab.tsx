import { useEffect, useState } from "react";
import { Brain, Building2, FlaskConical, Play, ImageOff, Gauge, Info } from "lucide-react";
import { api, humanize } from "../api";
import { useSession } from "../app";
import { Btn, Card, Field, Hash, Status, Empty } from "../ui";
import { RiskResult, LENDER_V3_HEALTHY, LENDER_V3_STRESS } from "./loan/Risk";

const V3_IMAGES = [
  { n: "roc.png", label: "ROC curve" },
  { n: "precision_recall.png", label: "Precision-recall" },
  { n: "calibration.png", label: "Calibration curve" },
];

const BORROWER_V3_PRESETS: Record<string, Record<string, string>> = {
  "Steady salaried (synthetic)": {
    monthly_income: "65000",
    essential_monthly_expenditure: "19500",
    existing_monthly_emi: "2500",
    emergency_savings: "180000",
    requested_amount: "250000",
    tenure_months: "36",
    existing_debt: "40000",
    prior_credit_count: "3",
    active_credit_count: "1",
    late_payment_ratio: "0.02",
    card_mean_utilization: "0.18",
    historical_income_variability: "0.06",
  },
  "Thin file (synthetic)": {
    monthly_income: "28000",
    essential_monthly_expenditure: "11500",
    existing_monthly_emi: "0",
    emergency_savings: "45000",
    requested_amount: "180000",
    tenure_months: "36",
    existing_debt: "0",
    prior_credit_count: "",
    active_credit_count: "",
    late_payment_ratio: "",
    card_mean_utilization: "",
    historical_income_variability: "0.12",
  },
  "Stretched borrower (synthetic)": {
    monthly_income: "32000",
    essential_monthly_expenditure: "15500",
    existing_monthly_emi: "9500",
    emergency_savings: "8000",
    requested_amount: "550000",
    tenure_months: "24",
    existing_debt: "320000",
    prior_credit_count: "6",
    active_credit_count: "5",
    late_payment_ratio: "0.35",
    card_mean_utilization: "0.78",
    historical_income_variability: "0.38",
  },
};

export default function ModelLab() {
  const { session } = useSession();
  const role = session.persona.role;
  const [metrics, setMetrics] = useState<Record<string, any>>({});
  const [registry, setRegistry] = useState<any>(null);
  useEffect(() => {
    Promise.all(["borrower", "lender"].map((m) => api(`/ml/${m}/metrics`).catch(() => null))).then(([b, l]) =>
      setMetrics({ borrower: b, lender: l }),
    );
    api("/ml/health").then((h) => setRegistry(h.models)).catch(() => {});
  }, []);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="eyebrow">AI & Model Intelligence · V3 Synthetic Indian Risk Engines</div>
          <h1>AI model lab</h1>
          <p className="muted">
            Two independent V3 engines trained on synthetic Indian datasets: <b>XGBoost</b> on <b>SIHCR-V1</b> (20 borrower features) and <b>Logistic Regression</b> on <b>SIFIR-V1</b> (19 institutional features). Candidate algorithms are compared independently — they are <b>not</b> combined into an ensemble. Every number below is read directly from the verified V3 artifacts.
          </p>
        </div>
      </div>

      <div className="hint-box" style={{ marginBottom: 16 }}>
        <Info size={15} /> <b>Methodological Notes:</b> (1) <b>ROC-AUC is not accuracy</b>: ROC-AUC measures ranking separation across all cutoffs, whereas accuracy depends on a single probability threshold under class imbalance. (2) <b>Lender V3 advisory constraint</b>: Institutional distress is rare (~1% baseline), so Logistic Regression exhibits low test precision (<b>2.55%</b>) and reduced stress-test ROC-AUC (<b>0.631</b>); institutional outputs are strictly advisory. (3) Synthetic simulation only — not validated for real Indian lending.
      </div>

      <div className="grid-2">
        {(["borrower", "lender"] as const).map((m) => (
          <ModelCard key={m} model={m} data={metrics[m]} reg={registry?.[m]} />
        ))}
      </div>
      <div className="grid-2">
        <BorrowerPlayground enabled={role === "lender" || role === "admin"} />
        <LenderPlayground enabled={role === "auditor" || role === "admin"} />
      </div>
    </div>
  );
}

function ModelCard({ model, data, reg }: { model: "borrower" | "lender"; data: any; reg: any }) {
  const [img, setImg] = useState(V3_IMAGES[0].n);
  const [splitTab, setSplitTab] = useState<"test" | "stress" | "leaderboard">("test");
  const [broken, setBroken] = useState<Record<string, boolean>>({});
  const m = data?.metrics;
  const leaderboard = m?.leaderboard || [];
  const metricsTable = m?.metrics_table || [];
  const filteredRows = splitTab === "leaderboard" ? leaderboard : metricsTable.filter((r: any) => r.split === splitTab);

  return (
    <Card
      title={model === "borrower" ? "Borrower V3 Risk Engine" : "Lender Institutional V3 Engine"}
      icon={model === "borrower" ? <Brain size={18} /> : <Building2 size={18} />}
      sub={reg ? <>{reg.model_name} · {reg.model_version} · {reg.dataset} ({reg.feature_count} features) · <Status value={reg.status} /></> : "loading…"}
    >
      {reg?.checksum_sha256 && <Hash value={reg.checksum_sha256} label="artifact sha256" />}
      {!m ? <Empty>{data?.message || "Metrics unavailable for this role (Lender, Auditor or Admin required)."}</Empty> : (
        <>
          <div className="chips" style={{ marginTop: 10 }}>
            <button className={"chip " + (splitTab === "test" ? "on" : "")} onClick={() => setSplitTab("test")}>Held-out Test</button>
            <button className={"chip " + (splitTab === "stress" ? "on" : "")} onClick={() => setSplitTab("stress")}>Independent Stress Test</button>
            <button className={"chip " + (splitTab === "leaderboard" ? "on" : "")} onClick={() => setSplitTab("leaderboard")}>Validation Leaderboard</button>
          </div>
          <div style={{ overflowX: "auto", marginTop: 10 }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12.5px" }}>
              <thead>
                <tr style={{ borderBottom: "1px solid var(--line)", textAlign: "left" }}>
                  <th style={{ padding: "6px 4px" }}>Algorithm</th>
                  <th>ROC-AUC</th>
                  <th>Avg Prec</th>
                  {splitTab !== "leaderboard" && (
                    <>
                      <th>Acc</th>
                      <th>Prec</th>
                      <th>Recall</th>
                      <th>F1</th>
                      <th>Brier</th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody>
                {filteredRows.map((row: any) => (
                  <tr key={`${splitTab}-${row.algorithm}`} style={{ borderBottom: "1px solid rgba(255,255,255,0.06)", fontWeight: row.algorithm === m.champion ? 700 : 400 }}>
                    <td style={{ padding: "6px 4px" }}>
                      {row.algorithm} {row.algorithm === m.champion && <span className="pill low">champion</span>}
                    </td>
                    <td>{Number(row.roc_auc).toFixed(4)}</td>
                    <td>{Number(row.average_precision).toFixed(4)}</td>
                    {splitTab !== "leaderboard" && (
                      <>
                        <td>{Number(row.accuracy).toFixed(4)}</td>
                        <td>{Number(row.precision).toFixed(4)}</td>
                        <td>{Number(row.recall).toFixed(4)}</td>
                        <td>{Number(row.f1).toFixed(4)}</td>
                        <td>{Number(row.brier).toFixed(4)}</td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {model === "lender" && (
            <p className="warn-text small" style={{ marginTop: 8 }}>
              Champion Logistic Regression has test recall 77.3% but test precision 2.55% and stress ROC-AUC 0.631 due to extreme class imbalance & regime shift. Advisory use only.
            </p>
          )}
          <div className="chips" style={{ marginTop: 12 }}>
            {V3_IMAGES.map((x) => <button key={x.n} className={"chip " + (img === x.n ? "on" : "")} onClick={() => setImg(x.n)}>{x.label}</button>)}
          </div>
          <div className="artifact-img">
            {broken[img] ? <Empty icon={<ImageOff />}>Chart {img} not found for {model}.</Empty> :
              <img key={img} src={`${import.meta.env.VITE_API_URL || "/api"}/ml/artifacts/${model}/${img}`} alt={`${model} ${img}`} onError={() => setBroken((b) => ({ ...b, [img]: true }))} />}
          </div>
        </>
      )}
    </Card>
  );
}

function BorrowerPlayground({ enabled }: { enabled: boolean }) {
  const [f, setF] = useState(BORROWER_V3_PRESETS["Steady salaried (synthetic)"]);
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState("");
  async function run() {
    setErr("");
    try {
      const body: Record<string, number | null> = {};
      for (const [k, v] of Object.entries(f)) {
        if (v.trim() === "") {
          body[k] = null;
          continue;
        }
        if (isNaN(Number(v))) throw new Error(`${humanize(k)} must be numeric`);
        body[k] = Number(v);
      }
      setRes(await api("/ml/borrower/predict?loan_id=what-if-v3", { body }));
    } catch (e: any) {
      setErr(e?.message || "Inference failed");
      setRes(null);
    }
  }
  return (
    <Card title="What-if: Borrower V3 (XGBoost)" icon={<FlaskConical size={18} />} sub="Raw INR inputs -> V3 feature engineering -> calibrated XGBoost. Blank history stays null.">
      {!enabled ? <p className="role-note">Lender or admin only (server-enforced).</p> : (
        <>
          <div className="chips">{Object.keys(BORROWER_V3_PRESETS).map((p) => <button key={p} className="chip" onClick={() => { setF(BORROWER_V3_PRESETS[p]); setRes(null); setErr(""); }}>{p}</button>)}</div>
          <div className="form-grid tight">
            {Object.keys(f).map((k) => (
              <Field key={k} label={humanize(k)}>
                <input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} inputMode="decimal" placeholder="null if missing" />
              </Field>
            ))}
          </div>
          {err && <p className="bad-text">{err}</p>}
          <Btn onClick={run}><Play size={15} /> Run Borrower V3</Btn>
          {res && <RiskResult r={res} />}
        </>
      )}
    </Card>
  );
}

function LenderPlayground({ enabled }: { enabled: boolean }) {
  const [f, setF] = useState(LENDER_V3_HEALTHY);
  const [inst, setInst] = useState("SIFIR_SYNTH_BANK_01");
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState("");
  async function run() {
    setErr("");
    try {
      const body: Record<string, number> = {};
      for (const [k, v] of Object.entries(f)) {
        if (v.trim() === "") continue;
        if (isNaN(Number(v))) throw new Error(`${k} must be numeric`);
        body[k] = Number(v);
      }
      setRes(await api(`/ml/lender/predict?institution_id=${encodeURIComponent(inst)}`, { body }));
    } catch (e: any) {
      setErr(e?.message || "Inference failed");
      setRes(null);
    }
  }
  return (
    <Card title="What-if: Lender V3 (Logistic Regression)" icon={<Gauge size={18} />} sub="19 SIFIR-V1 institutional ratios & percentages -> 4Q stress probability (advisory only)">
      {!enabled ? <p className="role-note">Auditor or admin only (server-enforced).</p> : (
        <>
          <div className="chips">
            <button className="chip" onClick={() => { setF(LENDER_V3_HEALTHY); setRes(null); setErr(""); }}>Healthy synthetic</button>
            <button className="chip" onClick={() => { setF(LENDER_V3_STRESS); setRes(null); setErr(""); }}>Stressed synthetic</button>
          </div>
          <Field label="Synthetic Institution ID"><input value={inst} onChange={(e) => setInst(e.target.value)} /></Field>
          <div className="form-grid tight">
            {Object.keys(LENDER_V3_HEALTHY).map((k) => (
              <Field key={k} label={k}><input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} inputMode="decimal" /></Field>
            ))}
          </div>
          {err && <p className="bad-text">{err}</p>}
          <Btn variant="violet" onClick={run}><Play size={15} /> Score institution</Btn>
          {res && <RiskResult r={res} />}
        </>
      )}
    </Card>
  );
}
