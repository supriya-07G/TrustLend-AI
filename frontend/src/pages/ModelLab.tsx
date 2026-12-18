import { useEffect, useState } from "react";
import { Brain, Building2, FlaskConical, Play, ImageOff, Gauge } from "lucide-react";
import { api, humanize } from "../api";
import { useSession } from "../app";
import { Btn, Card, Field, Hash, Status, Empty } from "../ui";
import { CountUp } from "../fx";
import { RiskResult } from "./loan/Risk";

const IMAGES = [
  { n: "roc.png", label: "ROC curve" },
  { n: "precision_recall.png", label: "Precision–recall" },
  { n: "confusion.png", label: "Confusion matrix" },
  { n: "shap_summary.png", label: "SHAP feature impact" },
];
const METRICS = [
  { k: "roc_auc", label: "ROC AUC", hint: "ranking quality; 0.5 = random" },
  { k: "average_precision", label: "Avg precision", hint: "area under the PR curve" },
  { k: "precision", label: "Precision", hint: "flagged defaults that were real" },
  { k: "recall", label: "Recall", hint: "real defaults that were flagged" },
  { k: "f1", label: "F1", hint: "precision–recall balance" },
  { k: "brier", label: "Brier score", hint: "calibration error; lower is better" },
];

const BORROWER_PRESETS: Record<string, Record<string, string>> = {
  "Steady salaried": { monthly_income: "85000", requested_amount: "300000", tenure_months: "36", on_time_payments: "36", late_payments: "0", existing_debt: "20000", prior_credit_count: "3", DAYS_EMPLOYED: "-2200" },
  "Thin file": { monthly_income: "28000", requested_amount: "150000", tenure_months: "24", on_time_payments: "2", late_payments: "0", existing_debt: "0", prior_credit_count: "0", DAYS_EMPLOYED: "-200" },
  "Stretched": { monthly_income: "30000", requested_amount: "900000", tenure_months: "12", on_time_payments: "10", late_payments: "9", existing_debt: "400000", prior_credit_count: "8", DAYS_EMPLOYED: "-90" },
};
const BANK: Record<string, string> = {
  ASSET: "500000", LIAB: "450000", DEP: "400000", EQTOT: "50000", NETINC: "5000", CHBAL: "20000", LNLSNET: "300000",
  NAASSET: "2000", COREDEP: "300000", ROA: "1.0", ROE: "10.0", NIMY: "3.0", report_quarter: "4", asset_growth_yoy: "0.05", deposit_growth_yoy: "0.04",
};

export default function ModelLab() {
  const { session } = useSession();
  const role = session.persona.role;
  const [metrics, setMetrics] = useState<Record<string, any>>({});
  const [registry, setRegistry] = useState<any>(null);
  useEffect(() => {
    Promise.all(["borrower", "lender"].map((m) => api(`/ml/${m}/metrics`).catch(() => null))).then(([b, l]) => setMetrics({ borrower: b, lender: l }));
    api("/ml/health").then((h) => setRegistry(h.models)).catch(() => {});
  }, []);

  return (
    <div className="page">
      <div className="page-head">
        <div><div className="eyebrow">Dual-sided explainable AI</div><h1>AI model lab</h1>
          <p className="muted">Two XGBoost models trained offline: borrower default risk (Home Credit features) and lending-institution stress (FDIC call reports). Every number here comes from the loaded artifacts — nothing is simulated.</p></div>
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
  const [img, setImg] = useState(IMAGES[0].n);
  const [broken, setBroken] = useState<Record<string, boolean>>({});
  const m = data?.metrics;
  return (
    <Card title={model === "borrower" ? "Borrower credit-risk model" : "Institution risk model"} icon={model === "borrower" ? <Brain size={18} /> : <Building2 size={18} />}
      sub={reg ? <>{reg.model_name} v{reg.model_version} · <Status value={reg.status} /></> : "loading…"}>
      {reg?.checksum_sha256 && <Hash value={reg.checksum_sha256} label="artifact sha256" />}
      {!m ? <Empty>{data?.message || "Metrics unavailable for this persona."}</Empty> : (
        <>
          <div className="metric-grid">
            {METRICS.map((x, i) => (
              <div key={x.k} className="metric" style={{ animationDelay: i * 70 + "ms" }} title={x.hint}>
                <small>{x.label}</small>
                <b><CountUp value={m[x.k]} format={(n) => n.toFixed(3)} /></b>
                <div className="meter"><i className={x.k === "brier" ? "ok" : m[x.k] > 0.6 ? "ok" : m[x.k] > 0.25 ? "warn" : "bad"} style={{ width: Math.min(100, (x.k === "brier" ? 1 - m[x.k] * 5 : m[x.k]) * 100) + "%" }} /></div>
              </div>
            ))}
          </div>
          <p className="muted small">Held-out test set: {m.test_rows.toLocaleString("en-IN")} rows, {m.test_positives.toLocaleString("en-IN")} positives · champion {m.champion} · calibrated {String(m.calibrated)}.
            {model === "lender" && " Bank failures are extremely rare, so precision and recall are low by nature; the score is advisory only."}</p>
          <div className="chips">
            {IMAGES.map((x) => <button key={x.n} className={"chip " + (img === x.n ? "on" : "")} onClick={() => setImg(x.n)}>{x.label}</button>)}
          </div>
          <div className="artifact-img">
            {broken[img] ? <Empty icon={<ImageOff />}>This chart was not generated for the {model} model.</Empty> :
              <img key={img} src={`${import.meta.env.VITE_API_URL || "/api"}/ml/artifacts/${model}/${img}`} alt={`${model} ${img}`} onError={() => setBroken((b) => ({ ...b, [img]: true }))} />}
          </div>
        </>
      )}
    </Card>
  );
}

function BorrowerPlayground({ enabled }: { enabled: boolean }) {
  const [f, setF] = useState(BORROWER_PRESETS["Steady salaried"]);
  const [res, setRes] = useState<any>(null);
  async function run() {
    const body: Record<string, number> = {};
    for (const [k, v] of Object.entries(f)) {
      if (v.trim() === "") continue;
      if (isNaN(Number(v))) throw new Error(`${humanize(k)} must be a number`);
      body[k] = Number(v);
    }
    if (!(body.monthly_income > 0) || !(body.requested_amount > 0)) throw new Error("Income and amount must be above 0.");
    if (!(body.tenure_months >= 1)) throw new Error("Tenure must be at least 1 month.");
    setRes(await api(`/ml/borrower/predict?loan_id=what-if`, { body }));
  }
  return (
    <Card title="What-if: borrower" icon={<FlaskConical size={18} />} sub="Change the inputs and re-score instantly. Nothing is saved.">
      {!enabled ? <p className="role-note">Lender or admin only (server-enforced).</p> : (
        <>
          <div className="chips">{Object.keys(BORROWER_PRESETS).map((p) => <button key={p} className="chip" onClick={() => { setF(BORROWER_PRESETS[p]); setRes(null); }}>{p}</button>)}</div>
          <div className="form-grid tight">
            {Object.keys(f).map((k) => (
              <Field key={k} label={k === "DAYS_EMPLOYED" ? "Days employed (negative = before today)" : humanize(k)}>
                <input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} inputMode="decimal" />
              </Field>
            ))}
          </div>
          <Btn onClick={run}><Play size={15} /> Score</Btn>
          {res && <RiskResult r={res} />}
        </>
      )}
    </Card>
  );
}

function LenderPlayground({ enabled }: { enabled: boolean }) {
  const [f, setF] = useState(BANK);
  const [inst, setInst] = useState("bank_issuing");
  const [res, setRes] = useState<any>(null);
  async function run() {
    const body: Record<string, number> = {};
    for (const [k, v] of Object.entries(f)) {
      if (v.trim() === "" || isNaN(Number(v))) throw new Error(`${k} must be a number`);
      body[k] = Number(v);
    }
    setRes(await api(`/ml/lender/predict?institution_id=${encodeURIComponent(inst)}`, { body }));
  }
  return (
    <Card title="What-if: institution" icon={<Gauge size={18} />} sub="FDIC-style call-report figures → stress probability">
      {!enabled ? <p className="role-note">Auditor or admin only (server-enforced). Lenders score their bank inside a loan's “AI risk” tab.</p> : (
        <>
          <Field label="Institution"><input value={inst} onChange={(e) => setInst(e.target.value)} /></Field>
          <div className="form-grid tight">
            {Object.keys(BANK).map((k) => <Field key={k} label={k}><input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} inputMode="decimal" /></Field>)}
          </div>
          <Btn variant="violet" onClick={run}><Play size={15} /> Score institution</Btn>
          {res && <RiskResult r={res} />}
        </>
      )}
    </Card>
  );
}
