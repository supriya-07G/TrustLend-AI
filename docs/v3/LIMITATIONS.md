# V3 Limitations & Responsible Use Statement

1. **Not Real-World Credit or Solvency Validation:** Models were trained strictly on synthetic Indian simulation data (`SIHCR-V1` and `SIFIR-V1`), not historical Indian bank NPAs or real CIBIL bureau defaults. Every prediction displays `"Synthetic simulation only; not validated for real Indian lending."`
2. **Lender Model Low Precision & Stress Drop:** Because institutional distress in `SIFIR-V1` has ~0.97% prevalence, the champion Logistic Regression exhibits low test precision (`0.0255`) and lower stress-test discrimination (`0.6309` ROC-AUC vs `0.8477` test ROC-AUC). Institutional scores must remain strictly **advisory**.
3. **ROC-AUC Is Not Accuracy:** High ROC-AUC measures ranking ordering across all thresholds; operational precision/recall depends strongly on class imbalance and selected decision thresholds (`0.2796` borrower, `0.006047` lender).
4. **Non-Causal Explanations:** `top_factors` reflect **baseline-replacement sensitivity** (`p(x) - p(x_j = median)`) and do **not** establish causal financial relationships or SHAP Shapley attributions.
5. **No Automated Credit Decisions:** `human_review_required` is always `true`; ML assessments cannot approve/reject loans or bypass maker-checker and escrow controls.
6. **Thin-File Uncertainty:** Omitted bureau, POS, or credit card fields are filled using fitted training medians at inference time rather than fabricating credit history; thin-file uncertainty remains high.
