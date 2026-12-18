"""Centralized, generator-faithful V3 financial feature engineering for borrower and lender risk engines."""

from __future__ import annotations

import math
from typing import Any

from backend.ml.schemas.v3 import (
    BORROWER_V3_FEATURES,
    BorrowerRawFinancialInput,
    BorrowerRiskInputV3,
    LENDER_V3_FEATURES,
    LenderRiskInputV3,
)


def compute_reducing_balance_emi(principal: float, annual_rate: float, tenure_months: int) -> float:
    """Exact standard reducing-balance EMI amortization formula used in SIHCR-V1."""
    if principal <= 0 or tenure_months <= 0:
        raise ValueError("principal and tenure_months must be positive")
    if annual_rate <= 0:
        return round(principal / tenure_months, 2)
    r = annual_rate / 12.0
    fac = math.pow(1.0 + r, tenure_months)
    emi = principal * r * fac / max(fac - 1.0, 1e-12)
    return round(emi, 2)


def derive_borrower_v3_features(features: dict[str, Any]) -> BorrowerRiskInputV3:
    """Accept either precomputed V3 20-feature dict or raw INR household inputs.

    Never fabricates credit history counts or defaults missing bureau metrics to zero.
    """
    core_v3_keys = {
        "credit_income",
        "annuity_income",
        "credit_goods",
        "existing_debt_to_income",
        "total_foir",
        "essential_expense_to_income",
        "savings_to_monthly_obligation",
        "net_disposable_margin_ratio",
        "requested_tenure_years",
    }
    if core_v3_keys.issubset(features.keys()):
        cleaned = {k: features.get(k) for k in BORROWER_V3_FEATURES}
        return BorrowerRiskInputV3(**cleaned)

    required_raw = (
        "monthly_income",
        "requested_amount",
        "tenure_months",
        "essential_monthly_expenditure",
        "existing_monthly_emi",
        "emergency_savings",
        "existing_debt",
    )
    missing_req = [k for k in required_raw if features.get(k) is None or str(features.get(k)).strip() == ""]
    if missing_req:
        raise ValueError(
            "Missing required V3 borrower financial fields (cannot invent household cashflows): "
            + ", ".join(missing_req)
        )

    raw = BorrowerRawFinancialInput(
        monthly_income=features["monthly_income"],
        annual_income=features.get("annual_income"),
        essential_monthly_expenditure=features["essential_monthly_expenditure"],
        existing_monthly_emi=features["existing_monthly_emi"],
        requested_amount=features["requested_amount"],
        tenure_months=features["tenure_months"],
        proposed_emi=features.get("proposed_emi"),
        interest_rate_annual=features.get("interest_rate_annual", 0.13)
        if features.get("interest_rate_annual") is not None
        else 0.13,
        requested_goods_price=features.get("requested_goods_price"),
        existing_debt=features["existing_debt"],
        emergency_savings=features["emergency_savings"],
        historical_income_variability=features.get("historical_income_variability"),
        prior_credit_count=features.get("prior_credit_count"),
        active_credit_count=features.get("active_credit_count"),
        max_overdue_days=features.get("max_overdue_days"),
        late_payment_ratio=features.get("late_payment_ratio"),
        paid_installment_count=features.get("paid_installment_count"),
        on_time_payments=features.get("on_time_payments"),
        late_payments=features.get("late_payments"),
        bureau_delinquent_month_ratio=features.get("bureau_delinquent_month_ratio"),
        previous_refusal_ratio=features.get("previous_refusal_ratio"),
        pos_mean_days_past_due=features.get("pos_mean_days_past_due"),
        card_mean_utilization=features.get("card_mean_utilization"),
        mean_payment_delay=features.get("mean_payment_delay"),
    )

    monthly_income = float(raw.monthly_income)
    annual_income = float(raw.annual_income) if raw.annual_income is not None else monthly_income * 12.0
    if monthly_income <= 0.0 or annual_income <= 0.0:
        raise ValueError("monthly_income and annual_income must be positive")

    proposed_emi = (
        float(raw.proposed_emi)
        if raw.proposed_emi is not None
        else compute_reducing_balance_emi(float(raw.requested_amount), float(raw.interest_rate_annual), int(raw.tenure_months))
    )
    annualized_annuity = proposed_emi * 12.0
    goods_price = float(raw.requested_goods_price) if raw.requested_goods_price is not None else float(raw.requested_amount)
    if goods_price <= 0.0:
        raise ValueError("requested_goods_price must be positive")

    monthly_obligation = float(raw.essential_monthly_expenditure) + float(raw.existing_monthly_emi) + proposed_emi
    if monthly_obligation <= 0.0:
        raise ValueError("Total monthly obligations denominator must be positive")

    # Derive late_payment_ratio & paid_installment_count from repayment counts only if explicitly supplied (>0)
    late_ratio = raw.late_payment_ratio
    paid_count = raw.paid_installment_count
    if raw.on_time_payments is not None and raw.late_payments is not None:
        tot_obs = int(raw.on_time_payments) + int(raw.late_payments)
        if tot_obs > 0:
            if late_ratio is None:
                late_ratio = float(raw.late_payments) / float(tot_obs)
            if paid_count is None:
                paid_count = float(tot_obs)

    return BorrowerRiskInputV3(
        credit_income=round(float(raw.requested_amount) / annual_income, 6),
        annuity_income=round(annualized_annuity / annual_income, 6),
        credit_goods=round(float(raw.requested_amount) / goods_price, 6),
        existing_debt_to_income=round(float(raw.existing_debt) / annual_income, 6),
        total_foir=round((float(raw.existing_monthly_emi) + proposed_emi) / monthly_income, 6),
        essential_expense_to_income=round(float(raw.essential_monthly_expenditure) / monthly_income, 6),
        savings_to_monthly_obligation=round(float(raw.emergency_savings) / monthly_obligation, 6),
        net_disposable_margin_ratio=round((monthly_income - monthly_obligation) / monthly_income, 6),
        historical_income_variability=raw.historical_income_variability,
        requested_tenure_years=round(float(raw.tenure_months) / 12.0, 4),
        prior_credit_count=raw.prior_credit_count,
        active_credit_count=raw.active_credit_count,
        max_overdue_days=raw.max_overdue_days,
        late_payment_ratio=late_ratio,
        paid_installment_count=paid_count,
        bureau_delinquent_month_ratio=raw.bureau_delinquent_month_ratio,
        previous_refusal_ratio=raw.previous_refusal_ratio,
        pos_mean_days_past_due=raw.pos_mean_days_past_due,
        card_mean_utilization=raw.card_mean_utilization,
        mean_payment_delay=raw.mean_payment_delay,
    )


def derive_lender_v3_features(features: dict[str, Any]) -> LenderRiskInputV3:
    """Accept either direct V3 institutional ratio features or raw INR Lakhs balance-sheet inputs."""
    required_ratio_keys = {
        "equity_assets",
        "liabilities_assets",
        "deposits_assets",
        "income_assets",
        "cash_assets",
        "loans_deposits",
        "noncurrent_assets",
        "core_deposits",
        "roa",
        "roe",
        "nim",
        "crar_pct",
        "gnpa_pct",
    }
    if required_ratio_keys.issubset(features.keys()):
        cleaned = {k: features.get(k) for k in LENDER_V3_FEATURES}
        return LenderRiskInputV3(**cleaned)

    # Derive from raw statement balances (INR Lakhs) strictly preserving Asset = Liab + Equity
    raw_req = ("ASSET", "LIAB", "DEP", "EQTOT", "NETINC", "CHBAL", "LNLSNET", "NAASSET", "COREDEP", "ROA", "ROE", "NIMY", "report_quarter", "crar_pct", "gnpa_pct")
    missing_raw = [k for k in raw_req if features.get(k) is None]
    if missing_raw:
        raise ValueError("Missing required lender V3 ratio or statement fields: " + ", ".join(missing_raw))

    asset = float(features["ASSET"])
    liab = float(features["LIAB"])
    eqtot = float(features["EQTOT"])
    dep = float(features["DEP"])
    netinc = float(features["NETINC"])
    chbal = float(features["CHBAL"])
    lnlsnet = float(features["LNLSNET"])
    naasset = float(features["NAASSET"])
    coredep = float(features["COREDEP"])
    rq = int(features["report_quarter"])

    for name, val in [("ASSET", asset), ("LIAB", liab), ("DEP", dep), ("CHBAL", chbal), ("LNLSNET", lnlsnet), ("NAASSET", naasset), ("COREDEP", coredep)]:
        if not math.isfinite(val):
            raise ValueError(f"{name} must be finite")
    if asset <= 0 or dep <= 0:
        raise ValueError("ASSET and DEP must be strictly positive")
    if rq not in (1, 2, 3, 4):
        raise ValueError("report_quarter must be 1, 2, 3, or 4")
    if abs(asset - (liab + eqtot)) > 0.02 * asset:
        raise ValueError("Balance sheet accounting mismatch: ASSET must equal LIAB + EQTOT within 2% tolerance")

    return LenderRiskInputV3(
        equity_assets=round(eqtot / asset, 6),
        liabilities_assets=round(liab / asset, 6),
        deposits_assets=round(dep / asset, 6),
        income_assets=round((netinc / asset) * (4.0 / float(rq)), 6),
        cash_assets=round(chbal / asset, 6),
        loans_deposits=round(lnlsnet / dep, 6),
        noncurrent_assets=round(naasset / asset, 6),
        core_deposits=round(coredep / dep, 6),
        roa=float(features["ROA"]),
        roe=float(features["ROE"]),
        nim=float(features["NIMY"]),
        asset_growth_yoy=features.get("asset_growth_yoy"),
        deposit_growth_yoy=features.get("deposit_growth_yoy"),
        equity_ratio_change=features.get("equity_ratio_change"),
        cash_ratio_change=features.get("cash_ratio_change"),
        roa_change=features.get("roa_change"),
        deposit_growth_qoq=features.get("deposit_growth_qoq"),
        crar_pct=float(features["crar_pct"]),
        gnpa_pct=float(features["gnpa_pct"]),
    )
