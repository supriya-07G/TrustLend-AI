# P1 Test Evidence

## Run 2 (Full P1 Upgrade on `feature/p1-backend-ml-deployment`)
- **Command**: `python -m pytest -v`
- **Date**: 2026-12-18
- **Passed**: 6
  1. `test_health_and_missing_models_readiness`
  2. `test_missing_model_persists_waiting_and_blocks_disbursement`
  3. `test_jwt_verification_and_rbac_abac`
  4. `test_maker_checker_and_credit_share_limits`
  5. `test_full_happy_path_with_test_only_adapters`
  6. `test_outbox_durable_queue_idempotency_and_dlq_replay`
- **Failed**: 0
- **Skipped**: 0
- **External Dependencies**: Local SQLite DB; test-only DI adapters used in `test_full_happy_path_with_test_only_adapters`.
- **Known Limitations**: Real Supabase PostgreSQL, Railway live deploy, genuine `.pkl` models, and live P2/P3 services not yet connected.
