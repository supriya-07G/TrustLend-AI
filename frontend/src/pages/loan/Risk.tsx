import { useState } from "react";
import { Brain, Building2, Play, TrendingUp, TrendingDown, Info } from "lucide-react";
import { api, humanize } from "../../api";
import { Btn, Card, Empty, Field } from "../../ui";
import { RiskGauge, Typewriter } from "../../fx";
import { useLoan, canAct, RoleNote } from "../LoanDetail";

export const FEATURE_LABELS: Record<string, string> = {
  AMT_INCOME_TOTAL: "Annual income",
  AMT_CREDIT: "Loan amount",
  AMT_ANNUITY: "Annual repayment burden",
  AMT_GOODS_PRICE: "Financed value",
  DAYS_EMPLOYED: "Employment length",
  outstanding_debt: "Existing debt",
  late_payment_ratio: "Late payment ratio",
  paid_installment_count: "Instalments paid",
  prior_credit_count: "Prior credits",
  credit_to_income: "Credit-to-income ratio",
  annuity_to_income: "Repayment-to-income ratio",
  loans_deposits: "Loans-to-deposits",
  nim: "Net interest margin",
  cash_assets: "Cash-to-assets",
  roa: "Return on assets",
  log_assets: "Bank size (log assets)",
};

export function Factors({ factors }: { factors: any[] }) {
  const max = Math.max(1e-12, ...factors.map((f) => Math.abs(f.importance_or_contribution)));
  return (
    <div className="factors">
      {factors.map((f, i) => {
        const up = f.direction === "increases_risk";
        return (
          <div key={f.feature} className={"factor " + (up ? "up" : "down")} style={{ animationDelay: i * 90 + "ms" }}>
            <span className="f-name">{up ? <TrendingUp size={14} /> : <TrendingDown size={14} />} {FEATURE_LABELS[f.feature] || humanize(f.feature)} <code>{f.feature}</code></span>
            <div className="f-bar"><i style={{ width: (Math.abs(f.importance_or_contribution) / max) * 100 + "%" }} /></div>
            <small>{up ? "raises risk" : "lowers risk"} · {f.importance_or_contribution.toExponential(2)}</small>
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
        <div className="model-tag"><Brain size={14} /> {r.model_name} v{r.model_version} {r.is_genuine !== false && <span className="pill low">live inference</span>}</div>
        <h4>Top factors behind this score</h4>
        <Factors factors={r.top_factors || []} />
        <p className="explain"><Info size={14} /> <Typewriter text={r.explanation || ""} /></p>
        <small className="muted">{r.disclaimer}</small>
      </div>
    </div>
  );
}

const BANK_SAMPLE: Record<string, string> = {
  ASSET: "500000", LIAB: "450000", DEP: "400000", EQTOT: "50000", NETINC: "5000", CHBAL: "20000", LNLSNET: "300000",
  NAASSET: "2000", COREDEP: "300000", ROA: "1.0", ROE: "10.0", NIMY: "3.0", report_quarter: "4", asset_growth_yoy: "0.05", deposit_growth_yoy: "0.04",
};
const BANK_STRESS: Record<string, string> = {
  ...BANK_SAMPLE, EQTOT: "8000", NETINC: "-12000", CHBAL: "4000", NAASSET: "38000", ROA: "-2.4", ROE: "-40", NIMY: "1.2", asset_growth_yoy: "-0.12", deposit_growth_yoy: "-0.2",
};

export default function Risk() {
  const { loan, role, act } = useLoan();
  const [lender, setLender] = useState<any>(null);
  const [bank, setBank] = useState<Record<string, string>>(BANK_SAMPLE);
  const mayRun = canAct(role, "borrower", "lender", "admin");
  const mayAdvise = canAct(role, "lender", "auditor", "admin");

  async function runBorrower() {
    await act("AI risk assessment", () => api(`/loans/${loan.loan_id}/risk-assessment`, { method: "POST" }), { success: "Risk scored by XGBoost and recorded" });
  }
  async function runLender() {
    const features: Record<string, number> = {};
    for (const [k, v] of Object.entries(bank)) {
      if (v.trim() === "" || isNaN(Number(v))) throw new Error(`${k} must be a number`);
      features[k] = Number(v);
    }
    const res = await act("Institution risk advisory", () => api(`/loans/${loan.loan_id}/lender-risk-assessment`, { body: features }), { success: "Lender-side model advisory computed" });
    if (res) setLender(res);
  }

  return (
    <div className="stack">
      <Card title="Borrower credit risk" icon={<Brain size={18} />} sub="Trained XGBoost model (Home Credit–style features) · real inference on this application"
        actions={mayRun && <Btn onClick={runBorrower} disabled={!loan.documents.length && loan.status === "SUBMITTED"}
          title={!loan.documents.length ? "Upload a document first: the contract needs a document reference before assessment" : ""}>
          <Play size={15} /> {loan.risk ? "Re-run assessment" : "Run AI assessment"}</Btn>}>
        {!mayRun && !loan.risk && <RoleNote roles={["borrower", "lender", "admin"]} />}
        {!loan.documents.length && loan.status === "SUBMITTED" && mayRun && <p className="hint-box">Upload a supporting document first — Lending.sol requires a document reference before a loan can be marked Assessed.</p>}
        {loan.risk ? <RiskResult r={loan.risk} /> : <Empty icon={<Brain />}>Not assessed yet. The score, its top contributing factors and a plain explanation appear here.</Empty>}
      </Card>

      <Card title="Lending institution risk (advisory)" icon={<Building2 size={18} />} sub="Second model scores the issuing bank's health from FDIC-style call-report figures. Advisory only — never overrides authorisation.">
        {!mayAdvise ? <RoleNote roles={["lender", "auditor", "admin"]} /> : (
          <>
            <div className="row-actions wrap">
              <button className="chip" onClick={() => setBank(BANK_SAMPLE)}>Healthy bank sample</button>
              <button className="chip" onClick={() => setBank(BANK_STRESS)}>Stressed bank sample</button>
              <span className="muted small">Units: thousands of USD as in the FDIC training data; ratios as reported; growth as decimals.</span>
            </div>
            <div className="form-grid tight">
              {Object.keys(BANK_SAMPLE).map((k) => (
                <Field key={k} label={k}>
                  <input value={bank[k]} onChange={(e) => setBank((b) => ({ ...b, [k]: e.target.value }))} inputMode="decimal" />
                </Field>
              ))}
            </div>
            <Btn variant="violet" onClick={runLender}><Play size={15} /> Score institution</Btn>
            {lender && (lender.status === "WAITING_FOR_MODEL" ? <p className="hint-box">{lender.message}</p> : <RiskResult r={lender} />)}
          </>
        )}
      </Card>
    </div>
  );
}
