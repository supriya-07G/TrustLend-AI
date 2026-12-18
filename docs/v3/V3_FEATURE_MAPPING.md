# V3 Feature Mapping & Financial Engineering Specification

All feature formulas match `TrustLend_India_Synthetic_Data_V1/generators/generate_borrower_dataset.py` and `generate_lender_dataset.py` verbatim. Implemented centrally in [`backend/ml/services/feature_engineering.py`](../../backend/ml/services/feature_engineering.py).

## 1. Borrower V3 (20 Exact Ordered Features — `SIHCR-V1`)

| # | V3 Feature | Formula from Raw INR Inputs | Permitted Null? | Missing Handling |
| :-: | :--- | :--- | :---: | :--- |
| 1 | `credit_income` | `requested_amount / (monthly_income * 12)` | No | Validated finite `> 0` |
| 2 | `annuity_income` | `(proposed_emi * 12) / (monthly_income * 12)` (`proposed_emi` computed via reducing-balance formula) | No | Validated finite `> 0` |
| 3 | `credit_goods` | `requested_amount / requested_goods_price` (defaults goods price = requested if unprovided) | No | Validated finite `> 0` |
| 4 | `existing_debt_to_income` | `existing_debt / (monthly_income * 12)` | No | Validated `>= 0` |
| 5 | `total_foir` | `(existing_monthly_emi + proposed_emi) / monthly_income` | No | Validated `>= 0` |
| 6 | `essential_expense_to_income` | `essential_monthly_expenditure / monthly_income` | No | Validated `>= 0` |
| 7 | `savings_to_monthly_obligation` | `emergency_savings / (essential_monthly_expenditure + existing_monthly_emi + proposed_emi)` | No | Validated `>= 0` |
| 8 | `net_disposable_margin_ratio` | `(monthly_income - essential_monthly_expenditure - existing_monthly_emi - proposed_emi) / monthly_income` | No | Validated finite |
| 9 | `historical_income_variability` | 36-month household income coefficient of variation | Yes | Training median (`0.1752`) |
| 10 | `requested_tenure_years` | `tenure_months / 12.0` | No | Validated `> 0` |
| 11 | `prior_credit_count` | Historical prior credit accounts | Yes | Training median (`3.0`) |
| 12 | `active_credit_count` | Active credit lines (`<= prior_credit_count` enforced) | Yes | Training median (`1.0`) |
| 13 | `max_overdue_days` | Historical maximum overdue days | Yes | Training median (`11.0`) |
| 14 | `late_payment_ratio` | `late_payments / (on_time_payments + late_payments)` in `[0, 1]` | Yes | Training median (`0.069307`) |
| 15 | `paid_installment_count` | Total historical observed installments | Yes | Training median (`35.0`) |
| 16 | `bureau_delinquent_month_ratio` | Share of delinquent bureau months in `[0, 1]` | Yes | Training median (`0.063919`) |
| 17 | `previous_refusal_ratio` | Refused / total prior applications in `[0, 1]` | Yes | Training median (`0.0`) |
| 18 | `pos_mean_days_past_due` | Consumer durable POS mean DPD | Yes | Training median (`0.0`) |
| 19 | `card_mean_utilization` | Revolving credit card utilization ratio | Yes | Training median (`0.2759`) |
| 20 | `mean_payment_delay` | Mean historical installment payment delay (days) | Yes | Training median (`1.303`) |

> Missing bureau/card fields remain `None` (`NaN`) until the fitted V3 median imputer processes them — **never** silently zero-filled in business logic.

## 2. Lender V3 (19 Exact Ordered Features — `SIFIR-V1`)
- **Decimal Ratios (`<= 1.0` scale):** `equity_assets`, `liabilities_assets`, `deposits_assets`, `income_assets`, `cash_assets`, `loans_deposits`, `noncurrent_assets`, `core_deposits`, `asset_growth_yoy`, `deposit_growth_yoy`, `equity_ratio_change`, `cash_ratio_change`, `deposit_growth_qoq`.
- **Percentage Units (`%` scale):** `roa`, `roe`, `nim`, `roa_change` (pp), `crar_pct` (`0–100`), `gnpa_pct` (`0–100`).
- **Balance Sheet Invariant:** Enforces `abs((equity_assets + liabilities_assets) - 1.0) <= 0.02` and `ASSET = LIAB + EQTOT` when converting raw INR Lakhs statements.
