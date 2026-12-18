import { useEffect, useMemo, useState } from "react";
import { FilePlus2, Sparkles, Calculator, Info, Send } from "lucide-react";
import { api, inr, pct, humanize } from "../api";
import { navigate } from "../app";
import { Card, Field, Btn, useToast } from "../ui";

const PRESETS = [
  {
    name: "Steady earner (synthetic)",
    note: "Clean cashflow, strong savings buffer",
    v: {
      purpose: "working_capital",
      requested_amount: "250000",
      tenure_months: "36",
      monthly_income: "65000",
      essential_monthly_expenditure: "19500",
      existing_monthly_emi: "2500",
      emergency_savings: "180000",
      existing_debt: "40000",
      historical_income_variability: "0.06",
      prior_credit_count: "3",
      active_credit_count: "1",
      on_time_payments: "22",
      late_payments: "1",
      max_overdue_days: "1",
      card_mean_utilization: "0.18",
      credit_history_months: "36",
    },
  },
  {
    name: "Thin file (synthetic)",
    note: "No bureau / card history (stays null)",
    v: {
      purpose: "education",
      requested_amount: "180000",
      tenure_months: "36",
      monthly_income: "28000",
      essential_monthly_expenditure: "11500",
      existing_monthly_emi: "0",
      emergency_savings: "45000",
      existing_debt: "0",
      historical_income_variability: "0.12",
      prior_credit_count: "",
      active_credit_count: "",
      on_time_payments: "",
      late_payments: "",
      max_overdue_days: "",
      card_mean_utilization: "",
      credit_history_months: "0",
    },
  },
  {
    name: "Stretched borrower (synthetic)",
    note: "High FOIR, low liquidity, overdue history",
    v: {
      purpose: "debt_consolidation",
      requested_amount: "550000",
      tenure_months: "24",
      monthly_income: "32000",
      essential_monthly_expenditure: "15500",
      existing_monthly_emi: "9500",
      emergency_savings: "8000",
      existing_debt: "320000",
      historical_income_variability: "0.38",
      prior_credit_count: "6",
      active_credit_count: "5",
      on_time_payments: "20",
      late_payments: "11",
      max_overdue_days: "38",
      card_mean_utilization: "0.78",
      credit_history_months: "24",
    },
  },
];

const PURPOSES = ["working_capital", "education", "equipment_purchase", "home_improvement", "medical", "debt_consolidation", "agriculture"];

type Form = Record<string, string>;
const EMPTY: Form = {
  purpose: "working_capital",
  issuing_institution_id: "bank_issuing",
  requested_amount: "",
  tenure_months: "",
  monthly_income: "",
  essential_monthly_expenditure: "",
  existing_monthly_emi: "",
  emergency_savings: "",
  existing_debt: "0",
  historical_income_variability: "0.12",
  prior_credit_count: "",
  active_credit_count: "",
  on_time_payments: "",
  late_payments: "",
  max_overdue_days: "",
  card_mean_utilization: "",
  credit_history_months: "0",
};

function optNum(val: string): number | null {
  const s = (val || "").trim();
  return s === "" ? null : Number(s);
}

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
    const isInt = (k: string) => /^\d+$/.test((f[k] || "").trim());
    if (!(num("requested_amount") > 0)) e.requested_amount = "Enter requested amount above ₹0.";
    else if (!/^\d+$/.test(f.requested_amount.trim())) e.requested_amount = "Use whole INR rupees for smart-contract compatibility.";
    if (!isInt("tenure_months") || num("tenure_months") < 1 || num("tenure_months") > 360) e.tenure_months = "Whole months between 1 and 360.";
    if (!(num("monthly_income") > 0)) e.monthly_income = "Enter monthly household income above ₹0.";
    for (const k of ["essential_monthly_expenditure", "existing_monthly_emi", "emergency_savings", "existing_debt"]) {
      if ((f[k] || "").trim() === "" || isNaN(num(k)) || num(k) < 0) e[k] = "Enter 0 or a positive INR amount.";
    }
    const prior = optNum(f.prior_credit_count), active = optNum(f.active_credit_count);
    if (prior !== null && active !== null && active > prior) e.active_credit_count = "Active credits cannot exceed prior credits.";
    const util = optNum(f.card_mean_utilization);
    if (util !== null && (isNaN(util) || util < 0 || util > 5)) e.card_mean_utilization = "Decimal utilization (e.g. 0.25 for 25%).";
    if (product) {
      if (num("requested_amount") < Number(product.min_amount) || num("requested_amount") > Number(product.max_amount))
        e.requested_amount = `${product.name} allows ${inr(product.min_amount)} – ${inr(product.max_amount)}.`;
    if (!e.requested_amount && limit && num("requested_amount") > Number(limit.available_amount))
      e.requested_amount = `Above your available borrowing limit (${inr(limit.available_amount)} of ${inr(limit.limit_amount)}).`;
      if (num("tenure_months") > product.max_tenure_months) e.tenure_months = `${product.name} allows up to ${product.max_tenure_months} months.`;
    }
    return e;
  }, [f, product, limit]);

  const amt = Number(f.requested_amount) || 0;
  const n = Number(f.tenure_months) || 0;
  const inc = Number(f.monthly_income) || 0;
  const annualInc = inc * 12;
  const essExp = Number(f.essential_monthly_expenditure) || 0;
  const exEmi = Number(f.existing_monthly_emi) || 0;
  const sav = Number(f.emergency_savings) || 0;
  const rateAnnual = product ? product.interest_rate_bps / 10000 : 0.13;
  const rMonth = rateAnnual / 12;
  const emi = amt && n ? (amt * rMonth * (1 + rMonth) ** n) / ((1 + rMonth) ** n - 1) : 0;
  const totalFoir = inc > 0 ? (exEmi + emi) / inc : 0;
  const monthlyObl = essExp + exEmi + emi;
  const netDisp = inc > 0 ? (inc - monthlyObl) / inc : 0;
  const savCover = monthlyObl > 0 ? sav / monthlyObl : 0;

  async function submit() {
    setTouched(true);
    if (Object.keys(errors).length) throw new Error("Fix the highlighted fields first.");
    const onT = optNum(f.on_time_payments), lateP = optNum(f.late_payments);
    const totalPaid = onT !== null && lateP !== null ? onT + lateP : null;
    const lateRatio = totalPaid && totalPaid > 0 && lateP !== null ? Number((lateP / totalPaid).toFixed(6)) : null;

    const loan = await api("/loans", {
      body: {
        requested_amount: f.requested_amount,
        tenure_months: Number(f.tenure_months),
        monthly_income: f.monthly_income,
        purpose: f.purpose,
        issuing_institution_id: f.issuing_institution_id,
        product_id: productId || undefined,
        repayment_history: {
          on_time_payments: onT ?? 0,
          late_payments: lateP ?? 0,
          existing_debt: f.existing_debt,
          credit_history_months: Number(f.credit_history_months || 0),
          annual_income: String(annualInc),
          essential_monthly_expenditure: f.essential_monthly_expenditure,
          existing_monthly_emi: f.existing_monthly_emi,
          emergency_savings: f.emergency_savings,
          interest_rate_annual: rateAnnual,
          historical_income_variability: optNum(f.historical_income_variability),
          prior_credit_count: optNum(f.prior_credit_count),
          active_credit_count: optNum(f.active_credit_count),
          max_overdue_days: optNum(f.max_overdue_days),
          paid_installment_count: totalPaid,
          late_payment_ratio: lateRatio,
          card_mean_utilization: optNum(f.card_mean_utilization),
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
          <div className="eyebrow">Step 1 · Synthetic INR application mapped to Borrower V3 (20 SIHCR-V1 features)</div>
          <h1>New loan application</h1>
        </div>
      </div>
      <div className="grid-2-1">
        <Card title="Household & loan details (INR)" icon={<FilePlus2 size={18} />} sub="Use synthetic INR values only — never enter real Aadhaar, PAN, bank accounts, or personal records">
          <div className="presets">
            <span className="muted"><Sparkles size={14} /> Prefill synthetic Indian household profile:</span>
            {PRESETS.map((p) => (
              <button key={p.name} className="chip" onClick={() => { setF((x) => ({ ...x, ...p.v })); setTouched(false); }}>
                <b>{p.name}</b> <small>{p.note}</small>
              </button>
            ))}
            <button className="chip" onClick={() => { setF(EMPTY); setTouched(false); }}>Clear</button>
          </div>
          {products.length > 0 && (
            <Field label="Loan product" hint={product ? `${inr(product.min_amount)} – ${inr(product.max_amount)} · up to ${product.max_tenure_months} months · ${pct(product.interest_rate_bps)} p.a.` : "Optional product bounds"}>
              <select value={productId} onChange={(e) => setProductId(e.target.value)}>
                <option value="">Standard synthetic rate (13.00% p.a.)</option>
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
            <Field label="Lending institution">
              <select value={f.issuing_institution_id} onChange={set("issuing_institution_id")}>
                <option value="bank_issuing">bank_issuing · TrustLend Issuing Bank</option>
                <option value="bank_partner_1">bank_partner_1 · Partner Bank</option>
              </select>
            </Field>
            <Field label="Requested loan amount (₹)" error={err("requested_amount")}>
              <input inputMode="numeric" value={f.requested_amount} onChange={set("requested_amount")} placeholder="e.g. 250000" />
              {limit && <small className="muted">Available to borrow: <b className="ok-text">{inr(limit.available_amount)}</b> of your {inr(limit.limit_amount)} limit</small>}
            </Field>
            <Field label="Requested tenure (months)" error={err("tenure_months")}>
              <input inputMode="numeric" value={f.tenure_months} onChange={set("tenure_months")} placeholder="e.g. 36" />
            </Field>
            <Field label="Monthly household income (₹/mo)" hint={inc ? `Annual = ${inr(annualInc)}/yr` : "Gross monthly household cashflow"} error={err("monthly_income")}>
              <input inputMode="decimal" value={f.monthly_income} onChange={set("monthly_income")} placeholder="e.g. 65000" />
            </Field>
            <Field label="Essential monthly expenditure (₹/mo)" hint="Food, housing, utilities, essentials" error={err("essential_monthly_expenditure")}>
              <input inputMode="decimal" value={f.essential_monthly_expenditure} onChange={set("essential_monthly_expenditure")} placeholder="e.g. 19500" />
            </Field>
            <Field label="Existing monthly EMI obligations (₹/mo)" hint="Sum of active monthly loan EMIs" error={err("existing_monthly_emi")}>
              <input inputMode="decimal" value={f.existing_monthly_emi} onChange={set("existing_monthly_emi")} placeholder="e.g. 2500" />
            </Field>
            <Field label="Emergency liquid savings (₹)" hint="Total cash / liquid reserve" error={err("emergency_savings")}>
              <input inputMode="decimal" value={f.emergency_savings} onChange={set("emergency_savings")} placeholder="e.g. 180000" />
            </Field>
            <Field label="Outstanding existing debt (₹)" error={err("existing_debt")}>
              <input inputMode="decimal" value={f.existing_debt} onChange={set("existing_debt")} />
            </Field>
            <Field label="Income variability (CV, optional)" hint="Std/Mean across months (e.g. 0.08 salaried, 0.35 seasonal)">
              <input inputMode="decimal" value={f.historical_income_variability} onChange={set("historical_income_variability")} placeholder="leave blank if unknown" />
            </Field>
            <Field label="Prior credit accounts (optional)" hint="Blank stays null (not invented as 0)">
              <input inputMode="numeric" value={f.prior_credit_count} onChange={set("prior_credit_count")} placeholder="null if thin file" />
            </Field>
            <Field label="Active credit accounts (optional)" error={err("active_credit_count")}>
              <input inputMode="numeric" value={f.active_credit_count} onChange={set("active_credit_count")} placeholder="<= prior accounts" />
            </Field>
            <Field label="On-time installments paid (optional)">
              <input inputMode="numeric" value={f.on_time_payments} onChange={set("on_time_payments")} placeholder="e.g. 22" />
            </Field>
            <Field label="Late installments count (optional)">
              <input inputMode="numeric" value={f.late_payments} onChange={set("late_payments")} placeholder="e.g. 1" />
            </Field>
            <Field label="Max overdue days (optional)">
              <input inputMode="numeric" value={f.max_overdue_days} onChange={set("max_overdue_days")} placeholder="e.g. 0" />
            </Field>
            <Field label="Card utilization decimal (optional)" hint="0.25 = 25% utilization" error={err("card_mean_utilization")}>
              <input inputMode="decimal" value={f.card_mean_utilization} onChange={set("card_mean_utilization")} placeholder="null if no card" />
            </Field>
          </div>
          <div className="form-foot">
            <Btn onClick={submit}><Send size={16} /> Submit application</Btn>
            <span className="muted">Submitting hashes only structural metadata on-chain; private household finances stay off-chain.</span>
          </div>
        </Card>

        <div className="stack">
          <Card title="V3 cashflow & EMI preview" icon={<Calculator size={18} />} sub="Exact amortization matching SIHCR-V1 formulas">
            <div className="id-row"><span>Proposed monthly EMI</span><b>{emi ? inr(Math.round(emi)) : "—"}</b></div>
            <div className="id-row"><span>Total FOIR (EMIs / Income)</span><b className={totalFoir > 0.5 ? "bad-text" : totalFoir > 0.35 ? "warn-text" : "ok-text"}>{inc ? (totalFoir * 100).toFixed(1) + "%" : "—"}</b></div>
            <div className="meter"><i style={{ width: Math.min(100, totalFoir * 100) + "%" }} className={totalFoir > 0.5 ? "bad" : totalFoir > 0.35 ? "warn" : "ok"} /></div>
            <div className="id-row"><span>Net disposable margin</span><b className={netDisp < 0.1 ? "bad-text" : "ok-text"}>{inc ? (netDisp * 100).toFixed(1) + "%" : "—"}</b></div>
            <div className="id-row"><span>Savings buffer</span><b>{monthlyObl > 0 ? savCover.toFixed(1) + " months" : "—"}</b></div>
          </Card>
          <Card title="Engineered Borrower V3 features" icon={<Info size={18} />} sub="Derived automatically by backend feature engineering">
            <div className="feature-map">
              <div><code>credit_income</code><span>{annualInc ? (amt / annualInc).toFixed(3) : "—"}</span><small>requested ÷ annual income</small></div>
              <div><code>annuity_income</code><span>{annualInc ? ((emi * 12) / annualInc).toFixed(3) : "—"}</span><small>(EMI × 12) ÷ annual income</small></div>
              <div><code>total_foir</code><span>{inc ? totalFoir.toFixed(3) : "—"}</span><small>(existing EMI + proposed EMI) ÷ monthly income</small></div>
              <div><code>essential_expense_to_income</code><span>{inc ? (essExp / inc).toFixed(3) : "—"}</span><small>essential exp ÷ monthly income</small></div>
              <div><code>savings_to_monthly_obligation</code><span>{monthlyObl ? savCover.toFixed(2) : "—"}</span><small>savings ÷ (exp + all EMIs)</small></div>
            </div>
            <p className="muted small">Synthetic simulation only; not validated for real Indian lending. Missing bureau fields remain null and use V3 training median imputation.</p>
          </Card>
        </div>
      </div>
    </div>
  );
}
