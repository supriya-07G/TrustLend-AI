-- TrustLend AI - Migration 005: Additive V3 Risk Assessment Metadata Columns
-- Strictly non-destructive: preserves all historical V2 risk assessment records.

ALTER TABLE risk_assessments
    ADD COLUMN IF NOT EXISTS assessment_id VARCHAR(64),
    ADD COLUMN IF NOT EXISTS subject_id VARCHAR(64),
    ADD COLUMN IF NOT EXISTS training_dataset VARCHAR(64),
    ADD COLUMN IF NOT EXISTS training_data_type VARCHAR(32),
    ADD COLUMN IF NOT EXISTS prediction_target VARCHAR(128),
    ADD COLUMN IF NOT EXISTS prediction_horizon VARCHAR(32),
    ADD COLUMN IF NOT EXISTS review_threshold DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS review_flag BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS human_review_required BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS calibrated BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS explanation_method VARCHAR(64),
    ADD COLUMN IF NOT EXISTS artifact_checksum VARCHAR(128),
    ADD COLUMN IF NOT EXISTS disclaimer TEXT,
    ADD COLUMN IF NOT EXISTS input_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS output_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb;

CREATE INDEX IF NOT EXISTS idx_risk_assessment_id ON risk_assessments(assessment_id);
CREATE INDEX IF NOT EXISTS idx_risk_model_version ON risk_assessments(model_version);
