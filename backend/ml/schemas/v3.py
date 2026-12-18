"""Authoritative Pydantic V3 schemas matching V3 input_schema.json contracts."""

from __future__ import annotations

import math
from typing import Optional
from pydantic import BaseModel, Field, field_validator, model_validator

BORROWER_V3_FEATURES: list[str] = [
    "credit_income",
    "annuity_income",
    "credit_goods",
    "existing_debt_to_income",
    "total_foir",
    "essential_expense_to_income",
    "savings_to_monthly_obligation",
    "net_disposable_margin_ratio",
    "historical_income_variability",
    "requested_tenure_years",
    "prior_credit_count",
    "active_credit_count",
    "max_overdue_days",
    "late_payment_ratio",
    "paid_installment_count",
    "bureau_delinquent_month_ratio",
    "previous_refusal_ratio",
    "pos_mean_days_past_due",
    "card_mean_utilization",
    "mean_payment_delay",
]

LENDER_V3_FEATURES: list[str] = [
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
    "asset_growth_yoy",
    "deposit_growth_yoy",
    "equity_ratio_change",
    "cash_ratio_change",
    "roa_change",
    "deposit_growth_qoq",
    "crar_pct",
    "gnpa_pct",
]


def _check_finite(value: Optional[float], field_name: str) -> Optional[float]:
    if value is None:
        return None
    f = float(value)
    if not math.isfinite(f):
        raise ValueError(f"{field_name} must be a finite number (NaN/Inf rejected)")
    return f


class BorrowerRiskInputV3(BaseModel):
    """Exact 20-feature V3 contract for Borrower XGBoost model."""

    credit_income: float = Field(gt=0.0, le=100.0)
    annuity_income: float = Field(gt=0.0, le=20.0)
    credit_goods: float = Field(gt=0.0, le=10.0)
    existing_debt_to_income: float = Field(ge=0.0, le=100.0)
    total_foir: float = Field(ge=0.0, le=20.0)
    essential_expense_to_income: float = Field(ge=0.0, le=10.0)
    savings_to_monthly_obligation: float = Field(ge=0.0, le=500.0)
    net_disposable_margin_ratio: float = Field(ge=-20.0, le=1.0)
    historical_income_variability: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    requested_tenure_years: float = Field(gt=0.0, le=30.0)
    prior_credit_count: Optional[float] = Field(default=None, ge=0.0, le=200.0)
    active_credit_count: Optional[float] = Field(default=None, ge=0.0, le=200.0)
    max_overdue_days: Optional[float] = Field(default=None, ge=0.0, le=5000.0)
    late_payment_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    paid_installment_count: Optional[float] = Field(default=None, ge=0.0, le=5000.0)
    bureau_delinquent_month_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    previous_refusal_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    pos_mean_days_past_due: Optional[float] = Field(default=None, ge=0.0, le=5000.0)
    card_mean_utilization: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    mean_payment_delay: Optional[float] = Field(default=None, ge=0.0, le=5000.0)

    @field_validator("*", mode="before")
    @classmethod
    def _ensure_finite(cls, v, info):
        return _check_finite(v, info.field_name)

    @model_validator(mode="after")
    def _validate_cross_fields(self) -> "BorrowerRiskInputV3":
        if (
            self.active_credit_count is not None
            and self.prior_credit_count is not None
            and self.active_credit_count > self.prior_credit_count
        ):
            raise ValueError("active_credit_count cannot exceed prior_credit_count")
        return self

    def ordered_dict(self) -> dict[str, Optional[float]]:
        data = self.model_dump()
        return {k: data.get(k) for k in BORROWER_V3_FEATURES}


class BorrowerRawFinancialInput(BaseModel):
    """Raw INR household financial fields converted to V3 features without inventing missing credit history."""

    monthly_income: float = Field(gt=0.0, description="Monthly household income (INR)")
    annual_income: Optional[float] = Field(default=None, gt=0.0, description="Annual income (INR; defaults to 12 * monthly_income)")
    essential_monthly_expenditure: float = Field(ge=0.0, description="Essential monthly household expenditure (INR)")
    existing_monthly_emi: float = Field(ge=0.0, description="Existing monthly EMI obligations (INR)")
    requested_amount: float = Field(gt=0.0, description="Requested loan principal (INR)")
    tenure_months: int = Field(gt=0, le=360, description="Requested loan tenure in months")
    proposed_emi: Optional[float] = Field(default=None, gt=0.0, description="Proposed monthly EMI (INR)")
    interest_rate_annual: float = Field(default=0.13, gt=0.0, le=1.0, description="Annual nominal rate decimal (e.g. 0.13 = 13%)")
    requested_goods_price: Optional[float] = Field(default=None, gt=0.0, description="Underlying financed goods/asset value (INR)")
    existing_debt: float = Field(ge=0.0, description="Outstanding debt balance (INR)")
    emergency_savings: float = Field(ge=0.0, description="Liquid emergency savings (INR)")
    historical_income_variability: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    # Optional historical credit indicators (explicitly permitted null -> median imputed by trained model)
    prior_credit_count: Optional[float] = Field(default=None, ge=0.0, le=200.0)
    active_credit_count: Optional[float] = Field(default=None, ge=0.0, le=200.0)
    max_overdue_days: Optional[float] = Field(default=None, ge=0.0, le=5000.0)
    late_payment_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    paid_installment_count: Optional[float] = Field(default=None, ge=0.0, le=5000.0)
    on_time_payments: Optional[int] = Field(default=None, ge=0)
    late_payments: Optional[int] = Field(default=None, ge=0)
    bureau_delinquent_month_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    previous_refusal_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    pos_mean_days_past_due: Optional[float] = Field(default=None, ge=0.0, le=5000.0)
    card_mean_utilization: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    mean_payment_delay: Optional[float] = Field(default=None, ge=0.0, le=5000.0)

    @field_validator("*", mode="before")
    @classmethod
    def _ensure_finite(cls, v, info):
        if info.field_name in ("tenure_months", "on_time_payments", "late_payments") and v is not None:
            return int(v)
        return _check_finite(v, info.field_name)


class LenderRiskInputV3(BaseModel):
    """Exact 19-feature V3 contract for Lender Logistic Regression model."""

    equity_assets: float = Field(ge=-0.5, le=1.0)
    liabilities_assets: float = Field(ge=0.0, le=1.5)
    deposits_assets: float = Field(ge=0.0, le=1.0)
    income_assets: float = Field(ge=-1.0, le=1.0)
    cash_assets: float = Field(ge=0.0, le=1.0)
    loans_deposits: float = Field(ge=0.0, le=10.0)
    noncurrent_assets: float = Field(ge=0.0, le=1.0)
    core_deposits: float = Field(ge=0.0, le=1.0)
    roa: float = Field(ge=-50.0, le=50.0)
    roe: float = Field(ge=-500.0, le=500.0)
    nim: float = Field(ge=-10.0, le=50.0)
    asset_growth_yoy: Optional[float] = Field(default=None, ge=-0.95, le=10.0)
    deposit_growth_yoy: Optional[float] = Field(default=None, ge=-0.95, le=10.0)
    equity_ratio_change: Optional[float] = Field(default=None, ge=-1.0, le=1.0)
    cash_ratio_change: Optional[float] = Field(default=None, ge=-1.0, le=1.0)
    roa_change: Optional[float] = Field(default=None, ge=-50.0, le=50.0)
    deposit_growth_qoq: Optional[float] = Field(default=None, ge=-0.95, le=5.0)
    crar_pct: float = Field(ge=0.0, le=100.0)
    gnpa_pct: float = Field(ge=0.0, le=100.0)

    @field_validator("*", mode="before")
    @classmethod
    def _ensure_finite(cls, v, info):
        return _check_finite(v, info.field_name)

    @model_validator(mode="after")
    def _validate_accounting_and_units(self) -> "LenderRiskInputV3":
        if abs((self.equity_assets + self.liabilities_assets) - 1.0) > 0.02:
            raise ValueError(
                "Accounting inconsistency: equity_assets + liabilities_assets must equal 1.0 (+/- 0.02)"
            )
        if self.deposits_assets > self.liabilities_assets + 0.02:
            raise ValueError("deposits_assets cannot exceed liabilities_assets")
        return self

    def ordered_dict(self) -> dict[str, Optional[float]]:
        data = self.model_dump()
        return {k: data.get(k) for k in LENDER_V3_FEATURES}
