# TrustLend AI · Member 3 demo

Use Node 24, npm and Python 3.12. From the repository root in a virtual environment run

    pip install -r backend/chain/requirements.txt
    npm ci --prefix blockchain
    npm ci --prefix backend/storage
    npm ci --prefix frontend

Start the following in separate terminals, in order. Keep all services on loopback. After restarting Hardhat, redeploy and restart the API.

    npm --prefix blockchain run node

    npm --prefix blockchain run deploy
    python -m uvicorn backend.chain.demo:app --port 8013

    VITE_API_URL=/api npm --prefix frontend run dev

Without VITE_API_URL the UI uses in-memory browser fixtures and never contacts the chain. Set VITE_API_URL=/api in frontend/.env.local if your shell cannot set it inline. Visit http://localhost:5173. Choose borrower, apply with synthetic values, upload a synthetic PDF, request assessment. Use the role selector and open the same application each time. A lender can reject with a reason or approve. The borrower accepts the displayed principal-only terms, the lender funds escrow and releases, then the borrower repays. The auditor can verify history and test a changed copy. Admin is read-only. Refresh to see other sessions.

## Verification

Run npm --prefix blockchain test against the running chain for independent deployment and state tests. See ../contract-tests/run.txt. Run npm --prefix frontend run build for type checking and bundling. For the browser test install playwright and reportlab with pip, run playwright install chromium and execute smoke.py from a fresh temporary directory with the three services running. Set TRUSTLEND_URL if Vite is on a different port. It creates sample.pdf, desktop.png and phone.png there.

## Handoff and limits

The local harness is intentionally ephemeral. Each demo role can issue a one-hour Ed25519 credential without a password. Never expose this development server or the unlocked local chain. One account per role, in-memory applications, whole simulated rupees and zero interest. The contract records funding as a state transition. No tokens change hands. Deployment generates blockchain/deployment.local.json with address and ABI. The audit verifier checks stored event metadata against the contract, not arbitrary edits to the database outside those events.

backend/storage/ipfs.py uses Helia UnixFS with a local IPFS blockstore, no public pinning or peer replication. upload returns DocumentReference. retrieve checks SHA-256. Keep documents synthetic. backend/chain/adapter.py returns ChainActionResult. P1 must authorize actions and validate documents before calling it. No real authentication, document intelligence, dispute resolution or underwriting is included here.

VITE_API_URL overrides the local Vite proxy. Use HANDOFF.md routes plus POST /demo/session/{role} returning token, GET /identity returning verified claims, GET /loans returning a role-scoped list with documents, risk, events, balance and optional stage (ACCEPTED or FUNDED), POST /loans/{id}/accept and /fund. Replace demo session issuance with P1 authentication before integration. POST decision uses decision APPROVED or REJECTED plus reason. Repayment uses amount. Upload uses multipart file. GET /documents/{id} returns verified PDF bytes. GET verify returns valid, with ?tamper=1 for the altered copy test. POST documents/analyze is a placeholder for P2.

## Notebook inputs for P1

The uploaded notebooks have no outputs or embedded datasets. The local assessment is a visibly labeled constant fixture. Replace it with the frozen P1 prediction response before judging.

* TrustLend_borrower_risk.ipynb expects Home Credit application_train.csv. Its target is repayment difficulty. Preserve the training units for AMT_INCOME_TOTAL, AMT_CREDIT, AMT_ANNUITY, AMT_GOODS_PRICE and DAYS_EMPLOYED. Do not feed monthly INR directly into annual totals. Check available columns and the employment sentinel.
* TrustLend_lender_risk.ipynb expects FDIC financial reports and failures joined by CERT, with FAILDATE relative to REPDTE. It estimates institutional failure within one year. Keep that separate from borrower risk.
* Use only permitted data, trained artifacts from a trusted source, matching preprocessing, calibration and model version. Never commit Kaggle data, keys or personal records.

## Optional P1 model mode

Tested against the separate P1 backend at commit 31e660f. In a separate checkout and virtual environment install that backend's requirements, run python ml/train.py to generate a fresh synthetic model and start python -m uvicorn backend.main:app --port 8000. Use a fresh demo database. In the P3 terminal replace the API startup command with

    P1_DEMO=1 python -m uvicorn backend.chain.demo:app --port 8013

This verifies the demo subject via P1 /users/me, creates a P1 loan using structured repayment history and requests the P1 risk assessment under that loan ID. The fixture is disabled in this mode. This model is separate from both Kaggle notebooks. The P3 harness still manages documents, decisions, escrow and repayment locally. These later actions do not update P1's database. Do not retry a failed submission without checking P1 for an existing record.
