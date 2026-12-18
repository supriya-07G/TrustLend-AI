import { useEffect, useMemo, useState } from "react";
import { FilePlus2, Sparkles, Calculator, Info, Send } from "lucide-react";
import { api, inr, pct, humanize } from "../api";
import { navigate } from "../app";
import { Card, Field, Btn, useToast } from "../ui";

const PRESETS = [
  { name: "Steady earner", note: "Clean history, modest ask", v: { purpose: "working_capital", requested_amount: "250000", tenure_months: "24", monthly_income: "65000", on_time_payments: "22", late_payments: "1", existing_debt: "40000", credit_history_months: "36" } },
  { name: "Student", note: "Thin credit file", v: { purpose: "education", requested_amount: "180000", tenure_months: "36", monthly_income: "22000", on_time_payments: "4", late_payments: "0", existing_debt: "0", credit_history_months: "8" } },
  { name: "Stretched borrower", note: "High debt, late payments", v: { purpose: "debt_consolidation", requested_amount: "900000", tenure_months: "12", monthly_income: "30000", on_time_payments: "10", late_payments: "9", existing_debt: "450000", credit_history_months: "20" } },
];
const PURPOSES = ["working_capital", "education", "equipment_purchase", "home_improvement", "medical", "debt_consolidation", "agriculture"];

type Form = Record<string, string>;
const EMPTY: Form = { purpose: "working_capital", requested_amount: "", tenure_months: "", monthly_income: "", on_time_payments: "12", late_payments: "0", existing_debt: "0", credit_history_months: "24", issuing_institution_id: "bank_issuing" };

export default function Apply() {
  const [f, setF] = useState<Form>(EMPTY);
  const [products, setProducts] = useState<any[]>([]);
  const [productId, setProductId] = useState("");
  const [touched, setTouched] = useState(false);
  const [limit, setLimit] = useState<any>(null);
  const toast = useToast();
  useEffect(() => {
    api("/credit-limits/me").then(setLimit).catch(() => setLimit(null));
    api("/admin/loan-products").then((ps) => setProducts(ps.filter((p: any) => p.active))).catch(() => setProducts([]));
  }, []);
  const product = products.find((p) => p.product_id === productId);
  const set = (k: string) => (e: any) => setF((x) => ({ ...x, [k]: e.target.value }));

  const errors = useMemo(() => {
    const e: Record<string, string> = {};
    const num = (k: string) => Number(f[k]);
    const isInt = (k: string) => /^\d+$/.test(f[k].trim());
    if (!(num("requested_amount") > 0)) e.requested_amount = "Enter an amount above ₹0.";
    else if (!/^\d+$/.test(f.requested_amount.trim())) e.requested_amount = "Use whole rupees (the contract stores whole test rupees).";
    if (!isInt("tenure_months") || num("tenure_months") < 1 || num("tenure_months") > 360) e.tenure_months = "Whole months between 1 and 360.";
    if (!(num("monthly_income") > 0)) e.monthly_income = "Enter monthly income above ₹0.";
    for (const k of ["on_time_payments", "late_payments", "credit_history_months"]) if (!isInt(k)) e[k] = "Whole number, 0 or more.";
    if (!(num("existing_debt") >= 0) || f.existing_debt.trim() === "") e.existing_debt = "0 or more.";
    if (product) {
      if (num("requested_amount") < Number(product.min_amount) || num("requested_amount") > Number(product.max_amount))
        e.requested_amount = `${product.name} allows ${inr(product.min_amount)} – ${inr(product.max_amount)}.`;
    if (!e.requested_amount && limit && num("requested_amount") > Number(limit.available_amount))
      e.requested_amount = `Above your available borrowing limit (${inr(limit.available_amount)} of ${inr(limit.limit_amount)}).`;
      if (num("tenure_months") > product.max_tenure_months) e.tenure_months = `${product.name} allows up to ${product.max_tenure_months} months.`;
    }
    return e;
  }, [f, product, limit]);

  const amt = Number(f.requested_amount) || 0, n = Number(f.tenure_months) || 0, inc = Number(f.monthly_income) || 0;
  const rate = product ? product.interest_rate_bps / 10000 / 12 : 0.11 / 12;
  const emi = amt && n ? (amt * rate * (1 + rate) ** n) / ((1 + rate) ** n - 1) : 0;
  const dti = inc ? ((emi + (Number(f.existing_debt) || 0) / Math.max(n, 1)) / inc) * 100 : 0;
  const onTime = Number(f.on_time_payments) || 0, late = Number(f.late_payments) || 0;

  async function submit() {
    setTouched(true);
    if (Object.keys(errors).length) throw new Error("Fix the highlighted fields first.");
    const loan = await api("/loans", {
      body: {
        requested_amount: f.requested_amount,
        tenure_months: Number(f.tenure_months),
        monthly_income: f.monthly_income,
        purpose: f.purpose,
        issuing_institution_id: f.issuing_institution_id,
        product_id: productId || undefined,
        repayment_history: {
          on_time_payments: Number(f.on_time_payments),
          late_payments: Number(f.late_payments),
          existing_debt: f.existing_debt,
          credit_history_months: Number(f.credit_history_months),
        },
      },
    });
    const tx = loan.events?.[0]?.chain_tx_hash;
    toast(tx ? { kind: "chain", title: "Application recorded on-chain", body: loan.loan_id, tx } : { kind: "ok", title: "Application submitted", body: loan.loan_id });
    navigate("/loan/" + loan.loan_id);
  }
  const err = (k: string) => (touched ? errors[k] : undefined);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="eyebrow">Step 1 of the lifecycle · creates the loan on-chain via Lending.applyFor()</div>
          <h1>New loan application</h1>
        </div>
      </div>
      <div className="grid-2-1">
        <Card title="Application details" icon={<FilePlus2 size={18} />} sub="Use synthetic values only — never real identity or bank data">
          <div className="presets">
            <span className="muted"><Sparkles size={14} /> Quick-fill a synthetic profile, or type your own:</span>
            {PRESETS.map((p) => (
              <button key={p.name} className="chip" onClick={() => { setF((x) => ({ ...x, ...p.v })); setTouched(false); }}>
                <b>{p.name}</b> <small>{p.note}</small>
              </button>
            ))}
            <button className="chip" onClick={() => { setF(EMPTY); setTouched(false); }}>Clear</button>
          </div>
          {products.length > 0 && (
            <Field label="Loan product" hint={product ? `${inr(product.min_amount)} – ${inr(product.max_amount)} · up to ${product.max_tenure_months} months · indicative ${pct(product.interest_rate_bps)} p.a.` : "Optional: checks your amount and tenure against the product limits"}>
              <select value={productId} onChange={(e) => setProductId(e.target.value)}>
                <option value="">No specific product</option>
                {products.map((p) => <option key={p.product_id} value={p.product_id}>{p.name}</option>)}
              </select>
            </Field>
          )}
          <div className="form-grid">
            <Field label="Purpose">
              <select value={f.purpose} onChange={set("purpose")}>
                {PURPOSES.map((p) => <option key={p} value={p}>{humanize(p)}</option>)}
              </select>
            </Field>
            <Field label="Lending institution" hint="The bank whose officers will review this loan">
              <select value={f.issuing_institution_id} onChange={set("issuing_institution_id")}>
                <option value="bank_issuing">bank_issuing · TrustLend Issuing Bank</option>
                <option value="bank_partner_1">bank_partner_1 · Partner Bank</option>
              </select>
            </Field>
            <Field label="Requested amount (₹)" error={err("requested_amount")}>
              <input inputMode="numeric" value={f.requested_amount} onChange={set("requested_amount")} placeholder="e.g. 250000" />
              {limit && <small className="muted">Available to borrow: <b className="ok-text">{inr(limit.available_amount)}</b> of your {inr(limit.limit_amount)} limit</small>}
            </Field>
            <Field label="Tenure (months)" error={err("tenure_months")}>
              <input inputMode="numeric" value={f.tenure_months} onChange={set("tenure_months")} placeholder="e.g. 24" />
            </Field>
            <Field label="Monthly income (₹)" error={err("monthly_income")}>
              <input inputMode="decimal" value={f.monthly_income} onChange={set("monthly_income")} placeholder="e.g. 65000" />
            </Field>
            <Field label="Existing debt (₹)" error={err("existing_debt")}>
              <input inputMode="decimal" value={f.existing_debt} onChange={set("existing_debt")} />
            </Field>
            <Field label="On-time payments (count)" error={err("on_time_payments")}>
              <input inputMode="numeric" value={f.on_time_payments} onChange={set("on_time_payments")} />
            </Field>
            <Field label="Late payments (count)" error={err("late_payments")}>
              <input inputMode="numeric" value={f.late_payments} onChange={set("late_payments")} />
            </Field>
            <Field label="Credit history (months)" error={err("credit_history_months")}>
              <input inputMode="numeric" value={f.credit_history_months} onChange={set("credit_history_months")} />
            </Field>
          </div>
          <div className="form-foot">
            <Btn onClick={submit}><Send size={16} /> Submit application</Btn>
            <span className="muted">Submitting records a SHA-256 reference of this application on the local Hardhat chain.</span>
          </div>
        </Card>

        <div className="stack">
          <Card title="Live affordability preview" icon={<Calculator size={18} />} sub="Client-side estimate, not a decision">
            <div className="id-row"><span>Estimated EMI</span><b>{emi ? inr(Math.round(emi)) : "—"}</b></div>
            <div className="id-row"><span>Indicative rate</span><b>{product ? pct(product.interest_rate_bps) : "11.00%"} p.a.</b></div>
            <div className="id-row"><span>Debt service / income</span><b className={dti > 50 ? "bad-text" : dti > 35 ? "warn-text" : "ok-text"}>{dti ? dti.toFixed(1) + "%" : "—"}</b></div>
            <div className="meter"><i style={{ width: Math.min(100, dti) + "%" }} className={dti > 50 ? "bad" : dti > 35 ? "warn" : "ok"} /></div>
            <div className="id-row"><span>On-time ratio</span><b>{onTime + late ? ((onTime / (onTime + late)) * 100).toFixed(0) + "%" : "—"}</b></div>
          </Card>
          <Card title="What the AI model will see" icon={<Info size={18} />} sub="Mapped by the backend into the trained XGBoost schema">
            <div className="feature-map">
              <div><code>AMT_INCOME_TOTAL</code><span>{inc ? inr(inc * 12) : "—"}</span><small>monthly income × 12</small></div>
              <div><code>AMT_CREDIT</code><span>{amt ? inr(amt) : "—"}</span><small>requested amount</small></div>
              <div><code>AMT_ANNUITY</code><span>{amt && n ? inr(Math.round((amt / n) * 12)) : "—"}</span><small>amount ÷ tenure × 12</small></div>
              <div><code>outstanding_debt</code><span>{inr(Number(f.existing_debt) || 0)}</span><small>existing debt</small></div>
              <div><code>late_payment_ratio</code><span>{onTime + late ? (late / (onTime + late)).toFixed(3) : "—"}</span><small>late ÷ all payments</small></div>
            </div>
            <p className="muted small">No protected attributes (gender, religion, caste, age) are collected or used. Unknown bureau history stays empty and is imputed by the model, never invented.</p>
          </Card>
        </div>
      </div>
    </div>
  );
}
