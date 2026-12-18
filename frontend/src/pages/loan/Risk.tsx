import { useState } from "react";
import { Brain, Building2, Play, TrendingUp, TrendingDown, Info, AlertTriangle } from "lucide-react";
import { api, humanize } from "../../api";
import { Btn, Card, Empty, Field } from "../../ui";
import { RiskGauge, Typewriter } from "../../fx";
import { useLoan, canAct, RoleNote } from "../LoanDetail";

export const FEATURE_LABELS: Record<string, string> = {
  credit_income: "Requested credit / annual income",
  annuity_income: "Annualized EMI / annual income",
  credit_goods: "Credit / goods value ratio",
  existing_debt_to_income: "Existing debt / annual income",
  total_foir: "Total EMI obligation ratio (FOIR)",
  essential_expense_to_income: "Essential expenditure / income",
  savings_to_monthly_obligation: "Emergency savings cover (months)",
  net_disposable_margin_ratio: "Net disposable income margin",
  historical_income_variability: "Historical income variability (CV)",
  requested_tenure_years: "Requested loan tenure (years)",
  prior_credit_count: "Prior credit accounts",
  active_credit_count: "Active credit accounts",
  max_overdue_days: "Max historical overdue (days)",
  late_payment_ratio: "Late payment ratio",
  paid_installment_count: "Paid installments count",
  bureau_delinquent_month_ratio: "Bureau delinquent month ratio",
  previous_refusal_ratio: "Previous refusal ratio",
  pos_mean_days_past_due: "POS mean days past due",
  card_mean_utilization: "Credit card utilization",
  mean_payment_delay: "Mean payment delay (days)",
  equity_assets: "Equity / total assets",
  liabilities_assets: "Liabilities / total assets",
  deposits_assets: "Deposits / total assets",
  income_assets: "Annualized net income / assets",
  cash_assets: "Cash & balances / assets",
  loans_deposits: "Net loans / deposits (CD ratio)",
  noncurrent_assets: "Noncurrent NPA assets / assets",
  core_deposits: "Core deposits / total deposits",
  roa: "Return on assets (RoA %)",
  roe: "Return on equity (RoE %)",
  nim: "Net interest margin (NIM %)",
  asset_growth_yoy: "YoY asset growth (decimal)",
  deposit_growth_yoy: "YoY deposit growth (decimal)",
  equity_ratio_change: "QoQ equity ratio change",
  cash_ratio_change: "QoQ cash ratio change",
  roa_change: "QoQ RoA change (pp)",
  deposit_growth_qoq: "QoQ deposit growth (decimal)",
  crar_pct: "Capital adequacy CRAR (%)",
  gnpa_pct: "Gross NPA ratio (%)",
};

export function Factors({ factors }: { factors: any[] }) {
  const max = Math.max(1e-12, ...factors.map((f) => Math.abs(f.delta_probability ?? f.importance_or_contribution)));
  return (
    <div className="factors">
      {factors.map((f, i) => {
        const dp = f.delta_probability !== undefined && f.delta_probability !== null
          ? Number(f.delta_probability)
          : (f.direction === "increases_risk" ? Number(f.importance_or_contribution) : -Number(f.importance_or_contribution));
        const up = f.direction === "increases_risk";
        return (
          <div key={f.feature} className={"factor " + (up ? "up" : "down")} style={{ animationDelay: i * 90 + "ms" }}>
            <span className="f-name">{up ? <TrendingUp size={14} /> : <TrendingDown size={14} />} {FEATURE_LABELS[f.feature] || humanize(f.feature)} <code>{f.feature}</code></span>
            <div className="f-bar"><i style={{ width: (Math.abs(dp) / max) * 100 + "%" }} /></div>
            <small>{up ? "raises risk" : "lowers risk"} ({dp >= 0 ? "+" : ""}{dp.toExponential(2)})</small>
          </div>
        );
      })}
    </div>
  );
}

export function RiskResult({ r }: { r: any }) {
  return (
    <div className="risk-result">
      <RiskGauge score={Number(r.risk_score)} category={r.risk_category} />
      <div className="risk-detail">
        <div className="model-tag">
          <Brain size={14} /> {r.model_name} · {r.model_version}
          {r.training_dataset && <span className="chip">{r.training_dataset} ({r.training_data_type || "synthetic"})</span>}
          {r.is_genuine !== false && <span className="pill low">calibrated inference</span>}
          {r.review_flag && <span className="pill medium">review flagged (&ge; {Number(r.review_threshold).toFixed(4)})</span>}
        </div>
        {r.prediction_target && (
          <small className="muted">Target: {r.prediction_target} · Horizon: {r.prediction_horizon} · Human review required</small>
        )}
        <h4>Top baseline-replacement sensitivity factors (not causal proof)</h4>
        <Factors factors={r.top_factors || []} />
        <p className="explain"><Info size={14} /> <Typewriter text={r.explanation || ""} /></p>
        <small className="muted">{r.disclaimer}</small>
      </div>
    </div>
  );
}

export const LENDER_V3_HEALTHY: Record<string, string> = {
  equity_assets: "0.148528",
  liabilities_assets: "0.851472",
  deposits_assets: "0.829958",
  income_assets: "0.0225",
  cash_assets: "0.0825",
  loans_deposits: "0.785",
  noncurrent_assets: "0.015",
  core_deposits: "0.845",
  roa: "1.65",
  roe: "13.2",
  nim: "3.65",
  asset_growth_yoy: "0.085",
  deposit_growth_yoy: "0.078",
  equity_ratio_change: "0.0021",
  cash_ratio_change: "0.0012",
  roa_change: "0.08",
  deposit_growth_qoq: "0.018",
  crar_pct: "18.5",
  gnpa_pct: "2.4",
};

export const LENDER_V3_STRESS: Record<string, string> = {
  equity_assets: "0.075",
  liabilities_assets: "0.925",
  deposits_assets: "0.865",
  income_assets: "-0.008",
  cash_assets: "0.024",
  loans_deposits: "0.91",
  noncurrent_assets: "0.072",
  core_deposits: "0.66",
  roa: "-0.75",
  roe: "-9.5",
  nim: "2.15",
  asset_growth_yoy: "-0.045",
  deposit_growth_yoy: "-0.082",
  equity_ratio_change: "-0.018",
  cash_ratio_change: "-0.021",
  roa_change: "-0.95",
  deposit_growth_qoq: "-0.055",
  crar_pct: "9.8",
  gnpa_pct: "9.4",
};

const PCT_FIELDS = new Set(["roa", "roe", "nim", "crar_pct", "gnpa_pct"]);

export default function Risk() {
  const { loan, role, act } = useLoan();
  const [lender, setLender] = useState<any>(null);
  const [bank, setBank] = useState<Record<string, string>>(LENDER_V3_HEALTHY);
  const [lenderErr, setLenderErr] = useState<string>("");
  const mayRun = canAct(role, "borrower", "lender", "admin");
  const mayAdvise = canAct(role, "lender", "auditor", "admin");

  async function runBorrower() {
    await act("AI risk assessment", () => api(`/loans/${loan.loan_id}/risk-assessment`, { method: "POST" }), { success: "Risk scored by Borrower V3 (XGBoost)" });
  }
  async function runLender() {
    setLenderErr("");
    try {
      const features: Record<string, number> = {};
      for (const [k, v] of Object.entries(bank)) {
        if (v.trim() === "") continue;
        if (isNaN(Number(v))) throw new Error(`${k} must be numeric`);
        features[k] = Number(v);
      }
      if (Math.abs((features.equity_assets ?? 0) + (features.liabilities_assets ?? 0) - 1.0) > 0.02) {
        throw new Error("Accounting check: equity_assets + liabilities_assets must equal 1.0 (+/- 0.02)");
      }
      const res = await act("Institution risk advisory", () => api(`/loans/${loan.loan_id}/lender-risk-assessment`, { body: features }), { success: "Lender V3 advisory score computed" });
      if (res) setLender(res);
    } catch (e: any) {
      setLenderErr(e?.message || "Institution assessment failed");
    }
  }

  return (
    <div className="stack">
      <Card title="Borrower credit risk (V3 · XGBoost · SIHCR-V1)" icon={<Brain size={18} />} sub="Simulated 12-month >=90 DPD model · Requires human review · Never auto-approves"
        actions={mayRun && <Btn onClick={runBorrower} disabled={!loan.documents.length && loan.status === "SUBMITTED"}
          title={!loan.documents.length ? "Upload a document first: Lending.sol needs a document reference before assessment" : ""}>
          <Play size={15} /> {loan.risk ? "Re-run assessment" : "Run V3 risk assessment"}</Btn>}>
        {!mayRun && !loan.risk && <RoleNote roles={["borrower", "lender", "admin"]} />}
        {!loan.documents.length && loan.status === "SUBMITTED" && mayRun && <p className="hint-box">Upload a supporting document first — Lending.sol requires a document reference before recording assessment on-chain.</p>}
        {loan.risk ? <RiskResult r={loan.risk} /> : <Empty icon={<Brain />}>Not assessed yet. Click "Run V3 risk assessment" to compute simulated probability and sensitivity factors.</Empty>}
      </Card>

      <Card title="Lending institution risk advisory (V3 · Logistic Regression · SIFIR-V1)" icon={<Building2 size={18} />} sub="Fictional institutional indicators only (never enter private bank filings). Decimal ratios vs % clearly labelled. Advisory only.">
        {!mayAdvise ? <RoleNote roles={["lender", "auditor", "admin"]} /> : (
          <>
            <div className="row-actions wrap">
              <button className="chip" onClick={() => { setBank(LENDER_V3_HEALTHY); setLenderErr(""); }}>Synthetic healthy institution</button>
              <button className="chip" onClick={() => { setBank(LENDER_V3_STRESS); setLenderErr(""); }}>Synthetic stressed institution</button>
              <span className="muted small">Ratios (equity_assets, etc.) are decimals; roa, roe, nim, crar_pct, gnpa_pct are percentages (%).</span>
            </div>
            <div className="form-grid tight">
              {Object.keys(LENDER_V3_HEALTHY).map((k) => (
                <Field key={k} label={`${FEATURE_LABELS[k] || humanize(k)} (${PCT_FIELDS.has(k) ? "%" : "decimal"})`}>
                  <input value={bank[k]} onChange={(e) => setBank((b) => ({ ...b, [k]: e.target.value }))} inputMode="decimal" />
                </Field>
              ))}
            </div>
            {lenderErr && <p className="bad-text"><AlertTriangle size={14} /> {lenderErr}</p>}
            <Btn variant="violet" onClick={runLender}><Play size={15} /> Score synthetic institution</Btn>
            {lender && (lender.status === "WAITING_FOR_MODEL" ? <p className="hint-box">{lender.message}</p> : <RiskResult r={lender} />)}
          </>
        )}
      </Card>
    </div>
  );
}
