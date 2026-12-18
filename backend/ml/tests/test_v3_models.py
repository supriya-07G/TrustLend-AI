"""Comprehensive V3 model parity, schema validation, checksum, persistence, and rollback tests."""

from __future__ import annotations

import json
import math
from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from backend.core import config as core_config
from backend.db.database import Base, SessionLocal, engine
from backend.db.models import LoanApplicationORM, RiskAssessmentORM
from backend.main import app
from backend.ml.adapters.v3 import BorrowerV3Adapter, LenderV3Adapter, _classify_v3
from backend.ml.predictor import ProductionModelInferenceAdapter
from backend.ml.registry import DualModelRegistry, ModelAvailability, model_registry
from backend.ml.schemas.v3 import BORROWER_V3_FEATURES, LENDER_V3_FEATURES

BORROWER_HEADERS = {"Authorization": "Bearer demo-borrower-token"}
LENDER_HEADERS = {"Authorization": "Bearer demo-lender-token"}
AUDITOR_HEADERS = {"Authorization": "Bearer demo-auditor-token"}
ADMIN_HEADERS = {"Authorization": "Bearer demo-admin-token"}

V3_DIR = Path("backend/ml/artifacts/v3")


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def test_v3_registry_initialization_and_checksums():
    reg = DualModelRegistry()
    reg.initialize()
    b = reg.get("borrower")
    l = reg.get("lender")

    assert b.status == ModelAvailability.READY
    assert b.model_name == "XGBoost"
    assert b.model_version == "V3"
    assert b.dataset_name == "SIHCR-V1"
    assert b.feature_count == 20
    assert b.reference_parity_verified is True

    assert l.status == ModelAvailability.READY
    assert l.model_name == "Logistic Regression"
    assert l.model_version == "V3"
    assert l.dataset_name == "SIFIR-V1"
    assert l.feature_count == 19
    assert l.reference_parity_verified is True

    summary = reg.readiness_summary()
    assert "artifact_path" not in summary["borrower"]
    assert summary["borrower"]["artifact_name"] == "portable_bundle.json"


def test_borrower_v3_reference_prediction_parity():
    reg = DualModelRegistry()
    reg.initialize()
    adapter = ProductionModelInferenceAdapter(reg)
    samples = json.loads((V3_DIR / "borrower" / "sample_predictions.json").read_text(encoding="utf-8"))
    assert len(samples) == 3

    for idx, item in enumerate(samples):
        res = adapter.predict_borrower(loan_id=f"parity_b_{idx}", features=item["input"])
        exp = item["output"]
        assert res.model_name == exp["model_name"] == "XGBoost"
        assert res.model_version == exp["model_version"] == "V3"
        assert res.risk_category.value == exp["risk_category"]
        assert res.review_flag == exp["review_flag"]
        assert res.human_review_required is True
        assert res.calibrated is True
        assert res.explanation_method == "baseline_replacement_sensitivity"
        assert res.disclaimer == "Synthetic simulation only; not validated for real Indian lending."
        assert math.isclose(float(res.risk_probability), float(exp["risk_score"]), abs_tol=1e-7, rel_tol=1e-4)

        assert [f.feature for f in res.top_factors] == [e["feature"] for e in exp["top_factors"]]
        for got_f, exp_f in zip(res.top_factors, exp["top_factors"]):
            assert math.isclose(float(got_f.delta_probability), float(exp_f["delta_probability"]), abs_tol=1e-6, rel_tol=1e-4)
            expected_dir = "increases_risk" if exp_f["delta_probability"] >= 0 else "decreases_risk"
            assert got_f.direction == expected_dir


def test_lender_v3_reference_prediction_parity():
    reg = DualModelRegistry()
    reg.initialize()
    adapter = ProductionModelInferenceAdapter(reg)
    samples = json.loads((V3_DIR / "lender" / "sample_predictions.json").read_text(encoding="utf-8"))
    assert len(samples) == 3

    for idx, item in enumerate(samples):
        res = adapter.predict_lender(institution_id=f"parity_l_{idx}", features=item["input"])
        exp = item["output"]
        assert res.model_name == exp["model_name"] == "Logistic Regression"
        assert res.model_version == exp["model_version"] == "V3"
        assert res.risk_category.value == exp["risk_category"]
        assert res.review_flag == exp["review_flag"]
        assert res.human_review_required is True
        assert res.disclaimer == "Synthetic simulation only; not validated for real Indian lending."
        assert math.isclose(float(res.risk_probability), float(exp["risk_score"]), abs_tol=1e-9, rel_tol=1e-6)

        assert [f.feature for f in res.top_factors] == [e["feature"] for e in exp["top_factors"]]
        for got_f, exp_f in zip(res.top_factors, exp["top_factors"]):
            assert math.isclose(float(got_f.delta_probability), float(exp_f["delta_probability"]), abs_tol=1e-9, rel_tol=1e-6)


def test_v3_threshold_boundaries_and_feature_engineering():
    reg = DualModelRegistry()
    reg.initialize()
    b_thresh = reg.get("borrower").pipeline["thresholds"]
    t = float(b_thresh["medium"])
    cat_low, _, flag_low = _classify_v3(t - 1e-6, b_thresh)
    cat_med, _, flag_med = _classify_v3(t, b_thresh)
    cat_high, _, flag_high = _classify_v3(t * 2.0, b_thresh)
    assert (cat_low.value, flag_low) == ("LOW", False)
    assert (cat_med.value, flag_med) == ("MEDIUM", True)
    assert (cat_high.value, flag_high) == ("HIGH", True)

    # Raw INR household cashflows -> exact V3 feature engineering (with permitted missing bureau fields)
    adapter = ProductionModelInferenceAdapter(reg)
    raw_thin = {
        "monthly_income": 40000,
        "essential_monthly_expenditure": 14000,
        "existing_monthly_emi": 2000,
        "emergency_savings": 90000,
        "existing_debt": 25000,
        "requested_amount": 150000,
        "tenure_months": 24,
        "prior_credit_count": None,
        "card_mean_utilization": None,
    }
    res = adapter.predict_borrower("loan_raw_thin", raw_thin)
    assert 0.0 <= float(res.risk_probability) <= 1.0
    assert res.model_name == "XGBoost"


def test_v3_input_validation_rejects_invalid_and_missing_data():
    with TestClient(app) as client:
        # Missing required household cashflows -> 422
        r1 = client.post(
            "/ml/borrower/predict?loan_id=bad_missing",
            json={"monthly_income": 40000, "requested_amount": 100000, "tenure_months": 12},
            headers=LENDER_HEADERS,
        )
        assert r1.status_code == 422

        # Invalid NaN / ratio > 1 / active > prior -> 422
        b_samples = json.loads((V3_DIR / "borrower" / "sample_predictions.json").read_text(encoding="utf-8"))
        bad_ratio = dict(b_samples[0]["input"], late_payment_ratio=1.5)
        assert client.post("/ml/borrower/predict?loan_id=bad_ratio", json=bad_ratio, headers=LENDER_HEADERS).status_code == 422

        bad_counts = dict(b_samples[0]["input"], prior_credit_count=2.0, active_credit_count=5.0)
        assert client.post("/ml/borrower/predict?loan_id=bad_counts", json=bad_counts, headers=LENDER_HEADERS).status_code == 422

        # NaN rejected (sent as raw JSON string / Infinity invalid JSON test via dict validation)
        with pytest.raises(ValueError):
            ProductionModelInferenceAdapter(model_registry).predict_borrower(
                "bad_nan", dict(b_samples[0]["input"], credit_income=float("nan"))
            )
        with pytest.raises(ValueError):
            ProductionModelInferenceAdapter(model_registry).predict_borrower(
                "bad_inf", dict(b_samples[0]["input"], annuity_income=float("inf"))
            )

        # Invalid lender accounting & percentage units -> 422
        l_samples = json.loads((V3_DIR / "lender" / "sample_predictions.json").read_text(encoding="utf-8"))
        bad_acct = dict(l_samples[0]["input"], equity_assets=0.50, liabilities_assets=0.90)
        assert client.post("/ml/lender/predict?institution_id=bad_acct", json=bad_acct, headers=AUDITOR_HEADERS).status_code == 422

        bad_pct = dict(l_samples[0]["input"], gnpa_pct=150.0)
        assert client.post("/ml/lender/predict?institution_id=bad_pct", json=bad_pct, headers=AUDITOR_HEADERS).status_code == 422

        # Zero denominator in raw lender statement -> 422
        assert (
            client.post(
                "/ml/lender/predict?institution_id=bad_zero",
                json={"ASSET": 0, "LIAB": 0, "EQTOT": 0, "DEP": 10, "NETINC": 1, "CHBAL": 1, "LNLSNET": 5, "NAASSET": 0, "COREDEP": 5, "ROA": 1.0, "ROE": 10.0, "NIMY": 3.0, "report_quarter": 4, "crar_pct": 15.0, "gnpa_pct": 2.0},
                headers=AUDITOR_HEADERS,
            ).status_code
            == 422
        )


def test_v3_checksum_corruption_and_readiness_degradation(monkeypatch, tmp_path):
    bad_manifest = tmp_path / "manifest.json"
    bad_manifest.write_text(
        json.dumps({"v3": {"borrower": {"sha256": "deadbeef" * 8}, "lender": {"sha256": "deadbeef" * 8}}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(core_config.settings, "model_manifest_path", str(bad_manifest))
    reg = DualModelRegistry()
    reg.initialize()
    assert reg.get("borrower").status == ModelAvailability.INVALID_CHECKSUM
    assert reg.get("lender").status == ModelAvailability.INVALID_CHECKSUM


def test_v3_persistence_and_historical_v2_preservation():
    with TestClient(app) as client:
        loan = client.post(
            "/loans",
            json={
                "requested_amount": 250000,
                "tenure_months": 36,
                "monthly_income": 65000,
                "repayment_history": {
                    "on_time_payments": 22,
                    "late_payments": 1,
                    "existing_debt": 40000,
                    "credit_history_months": 36,
                    "essential_monthly_expenditure": 19500,
                    "existing_monthly_emi": 2500,
                    "emergency_savings": 180000,
                },
            },
            headers=BORROWER_HEADERS,
        ).json()
        lid = loan["loan_id"]

        # Seed a legacy V2 historical record alongside V3 assessment to confirm preservation
        with SessionLocal() as db:
            db.add(
                RiskAssessmentORM(
                    loan_id=lid,
                    subject_type="BORROWER",
                    status="COMPLETED",
                    risk_category="LOW",
                    risk_score=8.2,
                    model_name="XGBoost",
                    model_version="2.0",
                    explanation="Historical V2 assessment",
                    is_genuine=True,
                )
            )
            db.commit()

        res = client.post(f"/loans/{lid}/risk-assessment", headers=BORROWER_HEADERS)
        assert res.status_code == 200
        body = res.json()
        assert body["model_version"] == "V3"
        assert body["training_dataset"] == "SIHCR-V1"
        assert body["artifact_checksum"]
        assert body["disclaimer"] == "Synthetic simulation only; not validated for real Indian lending."

        with SessionLocal() as db:
            rows = db.query(RiskAssessmentORM).filter(RiskAssessmentORM.loan_id == lid).all()
            versions = {r.model_version for r in rows}
            assert versions == {"2.0", "V3"}
            v3_row = next(r for r in rows if r.model_version == "V3")
            assert v3_row.training_dataset == "SIHCR-V1"
            assert isinstance(v3_row.input_snapshot, dict) and "monthly_income" in v3_row.input_snapshot
            assert isinstance(v3_row.output_snapshot, dict) and v3_row.output_snapshot.get("model_version") == "V3"


def test_v2_controlled_rollback(monkeypatch):
    monkeypatch.setattr(core_config.settings, "borrower_model_version", "V2")
    monkeypatch.setattr(core_config.settings, "lender_model_version", "V2")
    monkeypatch.setattr(core_config.settings, "borrower_model_path", "backend/ml/artifacts/v3/borrower/portable_bundle.json")
    monkeypatch.setattr(core_config.settings, "lender_model_path", "backend/ml/artifacts/v3/lender/portable_bundle.json")
    monkeypatch.setattr(core_config.settings, "model_manifest_path", "backend/ml/artifacts/manifest.json")

    reg = DualModelRegistry()
    reg.initialize()
    assert reg.get("borrower").model_version == "2.0"
    assert reg.get("lender").model_version == "2.0"

    b_sample = json.loads(Path("backend/ml/artifacts/v2/borrower/sample_input.json").read_text(encoding="utf-8"))
    l_sample = json.loads(Path("backend/ml/artifacts/v2/lender/sample_input.json").read_text(encoding="utf-8"))
    adapter = ProductionModelInferenceAdapter(reg)
    assert adapter.predict_borrower("rb_b", b_sample).model_version == "2.0"
    assert adapter.predict_lender("rb_l", l_sample).model_version == "2.0"
