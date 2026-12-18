# P1 Architectural Decisions

## DEC-001: No AWS Services — PostgreSQL-Backed Event-Driven Architecture
- **Decision**: Implement SNS/SQS-inspired publish-subscribe and durable queues using PostgreSQL (`event_outbox`, `job_queue`, `processed_events`, `failed_jobs`) with `FOR UPDATE SKIP LOCKED` rather than AWS SNS/SQS or Redis/RabbitMQ.
- **Reason**: Explicit project mandate to avoid AWS dependencies (`boto3`, IAM) and extra infrastructure during the 24h hackathon.
- **Alternatives**: AWS SNS/SQS (prohibited), Redis/Celery (unnecessary extra infra).
- **Affected Components**: `backend/events/`, `backend/worker.py`, `supabase/migrations/`.

## DEC-002: Missing-Model-Safe Dual ML Loader
- **Decision**: Backend starts cleanly when `borrower_risk_model.pkl` and `lender_risk_model.pkl` are absent, reporting `NOT_AVAILABLE` on `/ready` and `/ml/health`, persisting risk requests as `WAITING_FOR_MODEL`, and blocking disbursement until genuine assessments exist.
- **Reason**: Teammate is training models on Kaggle; fabricated scores are strictly forbidden.
- **Alternatives**: Synthetic baseline model in production (rejected per Section 3 & 19).
- **Affected Components**: `backend/ml/`, `backend/api/ml.py`, `backend/services/lending.py`.

## DEC-003: Integer Minor Units / Decimal for Monetary Values
- **Decision**: Store and compute monetary amounts using `Numeric(18, 2)` / `Decimal` (never `float`) to prevent floating-point rounding errors in escrow, disbursement, credit shares, and repayments.
- **Reason**: Financial safety requirement (Section 9).
- **Affected Components**: `backend/db/models.py`, `backend/schemas/`, `supabase/migrations/`.
