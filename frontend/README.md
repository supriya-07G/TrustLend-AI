# TrustLend frontend

React 19 + TypeScript + Vite 7 workspace for the full loan lifecycle. Every screen calls the real FastAPI backend (`backend.main`), with no in-browser simulation. Amounts are whole test rupees on a local Hardhat chain.

## Run

Start these from the repository root, each in its own terminal:

```bash
npm --prefix blockchain run node                    # local chain on 8545
npm --prefix blockchain run deploy                  # writes blockchain/deployment.local.json
python -m uvicorn backend.main:app --port 8000      # API (needs .env with ALLOW_DEMO_AUTH=true, ALLOW_DEMO_TOKENS=false, CHAIN_ENABLED=true, IPFS_ENABLED=true)
npm --prefix frontend ci && npm --prefix frontend run dev   # UI on http://localhost:5173
```

The dev server proxies `/api/*` to `TRUSTLEND_API_URL`, which defaults to `http://127.0.0.1:8000`. To point it at another port, put `TRUSTLEND_API_URL=http://127.0.0.1:8010` in `frontend/.env.local`.

For a single URL, run `npm --prefix frontend run build`. FastAPI then serves `frontend/dist` at `/`. For a hosted API, set `VITE_API_URL` to its HTTPS base (no trailing slash) before building. Never put secrets in `VITE_` variables.

## What each persona can do

| Persona | Credential | Main actions |
|---|---|---|
| Ananya Rao (borrower) | Ed25519 signed | Apply (presets or manual input, product limits, live EMI/DTI), upload or generate PDFs to IPFS, run the AI risk score, accept terms on-chain, counter-propose, repay, dispute, withdraw |
| Vikram Shah (borrower 2) | signed session | Shows ABAC: cannot read Ananya's loans |
| Priya Menon (maker) | signed session | Analyse documents with GenAI, score the institution, approve or reject with a reason, publish offers, propose authorisation, allocate credit shares, fund escrow, release funds, resolve disputes |
| Rahul Iyer (checker) | signed session | Approve, return or reject the maker's proposal. Self-approval is refused with HTTP 403 |
| Meera Das (partner bank) | signed session | Sees only loans where `bank_partner_1` holds a share |
| Karan Bose (auditor) | Ed25519 signed | Verify the hash chain (per-event recomputed SHA-256), tamper test, reconcile tx receipts, trust passport, advisories, model lab |
| Platform admin | Ed25519 signed | Loan products, users and permissions, model registry, job queue and dead-letter replay |

Sign out to change accounts. Choose the assigned portal, complete the password check and enter the one-time code. Without a mail provider, open the demo inbox on the verification screen. The server checks permissions again when the next account opens a loan.

The Codespaces preview starts a local SQLite API on port 8018 with legacy demo tokens disabled. Rebuild existing containers after pulling the configuration. The blockchain requires separate setup. Run python frontend/smoke.py against a fresh local server with the demo inbox enabled to test all four portals.

## Pages

- **Dashboard**: role-scoped loan list with progress, identity card (decoded signed claims), system health.
- **Loan workspace** (`#/loan/<id>`): an animated 9-stage stepper with on-chain badges, a "who acts next" banner, and tabs for Overview, Documents & GenAI, AI risk, Decision & terms (with negotiation), Authorisation & escrow (release gates, maker-checker, co-lending shares), Repayments (ledger and receipt checks), Disputes & review, Audit chain and Trust passport.
- **AI model lab**: held-out metrics, ROC, PR, confusion matrix and SHAP charts, plus what-if scoring for both models.
- **Access control tests**: 10 live checks (401, 403 and 422) against the running API.
- **Administration**: products, users, registry, queues.

## Testing tips

- Each blocked action shows the server's HTTP status and reason. To see the invalid paths, try: release before approval (409), the maker approving their own proposal (403), overpaying (422), credit shares above 100% (422), or a decimal amount (blocked client-side).
- The **Mismatched document** button generates a PDF whose figures differ from the application, so GenAI flags `MISMATCH` with the quoted evidence. Without a `GROK_API_KEY`, extraction is deterministic and capped at 50% confidence, so a matching document reads `REVIEW_REQUIRED`.
- Upload a document **before** running the risk score, because `Lending.sol` needs a document reference before a loan can be assessed.

## Portal registration

Choose Register on a portal, enter a name, an email address and a unique test password (12–128 characters), then verify the code. The local demo inbox simulates verification and does not prove ownership of a real email address. Keep the preview private and use synthetic information only. Registration uses the local portal service, not Supabase Auth.

Borrower accounts activate after verification. A trusted operator must independently check an applicant's identity and authority before approving a staff account. From the repository root, using the same Python environment and DATABASE_URL as the API, run the following with the registered email and the requested role (lender, auditor or admin).

    python -m backend.auth.approve officer@example.test lender

For Codespaces, use the preview database explicitly.

    DATABASE_URL=sqlite:///./codespaces.db .venv/bin/python -m backend.auth.approve officer@example.test lender

The lender role grants issuing-bank maker permissions only. The command cannot change the requested role. Public demo accounts cannot approve registrations. Apply migration 005 before using PostgreSQL. SQLite creates the table at startup.
