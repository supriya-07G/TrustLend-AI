"""Train and evaluate credit-risk models on synthetic application data."""

import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = [
    "requested_amount",
    "tenure_months",
    "monthly_income",
    "on_time_payments",
    "late_payments",
    "existing_debt",
    "credit_history_months",
    "late_ratio",
    "debt_to_income",
    "loan_to_annual_income",
]


def generate_synthetic_dataset(n_samples: int = 5000, seed: int = 42) -> pd.DataFrame:
    """Generate realistic synthetic borrower applications without sensitive attributes."""
    rng = np.random.default_rng(seed)

    monthly_income = rng.lognormal(mean=8.2, sigma=0.55, size=n_samples).clip(500, 30000)
    requested_amount = rng.lognormal(mean=9.0, sigma=0.7, size=n_samples).clip(500, 100000)
    tenure_months = rng.choice([6, 12, 18, 24, 36, 48, 60], size=n_samples)
    on_time_payments = rng.integers(0, 48, size=n_samples)
    late_payments = rng.poisson(lam=1.2, size=n_samples).clip(0, 20)
    existing_debt = (monthly_income * rng.uniform(0.0, 4.0, size=n_samples)).round(2)
    credit_history_months = rng.integers(3, 120, size=n_samples)

    total_payments = np.maximum(on_time_payments + late_payments, 1)
    late_ratio = late_payments / total_payments
    debt_to_income = (existing_debt + (requested_amount / tenure_months)) / monthly_income
    loan_to_annual_income = requested_amount / (monthly_income * 12.0)

    # Underlying risk logit
    logit = (
        -2.1
        + 2.8 * late_ratio
        + 0.45 * np.log1p(debt_to_income)
        + 1.2 * np.minimum(loan_to_annual_income, 3.0)
        - 0.015 * credit_history_months
        - 0.02 * on_time_payments
        + rng.normal(0, 0.45, size=n_samples)
    )
    prob = 1.0 / (1.0 + np.exp(-logit))
    default_label = (rng.uniform(0, 1, size=n_samples) < prob).astype(int)

    return pd.DataFrame(
        {
            "requested_amount": requested_amount.round(2),
            "tenure_months": tenure_months,
            "monthly_income": monthly_income.round(2),
            "on_time_payments": on_time_payments,
            "late_payments": late_payments,
            "existing_debt": existing_debt,
            "credit_history_months": credit_history_months,
            "late_ratio": late_ratio.round(4),
            "debt_to_income": debt_to_income.round(4),
            "loan_to_annual_income": loan_to_annual_income.round(4),
            "default": default_label,
        }
    )


def evaluate_model(name: str, pipeline: Pipeline, x_test: pd.DataFrame, y_test: pd.Series) -> dict:
    probs = pipeline.predict_proba(x_test)[:, 1]
    preds = (probs >= 0.5).astype(int)
    return {
        "model_name": name,
        "roc_auc": round(float(roc_auc_score(y_test, probs)), 4),
        "pr_auc": round(float(average_precision_score(y_test, probs)), 4),
        "precision": round(float(precision_score(y_test, preds, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, preds, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, preds, zero_division=0)), 4),
        "confusion_matrix": confusion_matrix(y_test, preds).tolist(),
    }


def main() -> None:
    df = generate_synthetic_dataset()
    x = df[FEATURES]
    y = df["default"]

    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.2, random_state=42, stratify=y
    )

    candidates = {
        "logistic_regression": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("classifier", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
            ]
        ),
        "random_forest": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("classifier", RandomForestClassifier(n_estimators=150, max_depth=8, class_weight="balanced", random_state=42)),
            ]
        ),
    }

    results = []
    best_name = ""
    best_pipeline = None
    best_pr_auc = -1.0

    for name, pipe in candidates.items():
        pipe.fit(x_train, y_train)
        metrics = evaluate_model(name, pipe, x_test, y_test)
        results.append(metrics)
        if metrics["pr_auc"] > best_pr_auc:
            best_pr_auc = metrics["pr_auc"]
            best_name = name
            best_pipeline = pipe

    Path("models").mkdir(exist_ok=True)
    Path("docs/ml-report").mkdir(parents=True, exist_ok=True)

    joblib.dump(best_pipeline, "models/model.joblib")
    Path("models/features.json").write_text(
        json.dumps(
            {
                "model_name": best_name,
                "model_version": "v1.0.0",
                "features": FEATURES,
                "dataset": "synthetic_credit_5000",
                "disclaimer": "Hackathon demonstration model on synthetic data; not for real credit decisions.",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    Path("docs/ml-report/metrics.json").write_text(
        json.dumps(
            {
                "champion": best_name,
                "test_size": len(y_test),
                "positive_rate": round(float(y.mean()), 4),
                "models": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Trained champion: {best_name} (PR-AUC={best_pr_auc:.4f})")


if __name__ == "__main__":
    main()
