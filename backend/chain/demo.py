"""Single-process localhost integration harness. No real identities, ML or funds."""

from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import FastAPI, HTTPException, Header, Request, Response
from fastapi.responses import JSONResponse
from backend.identity_proof.demo import issue, verify
from backend.storage.ipfs import upload, retrieve
from . import adapter

import os
import json
from urllib.request import Request as P1Request, urlopen

linked = os.getenv("P1_DEMO") == "1"


def p1(role, path, data=None):
    req = P1Request(
        "http://127.0.0.1:8000/" + path,
        data=json.dumps(data).encode() if data is not None else None,
        headers={
            "Authorization": f"Bearer demo-{role}-token",
            "Content-Type": "application/json",
        },
    )
    with urlopen(req, timeout=10) as res:
        return json.load(res)


app = FastAPI()
loans = {}
roles = ["borrower", "lender", "auditor", "admin"]


@app.exception_handler(Exception)
async def unavailable(request, exc):
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Technical hold. Check the node and deployment, then refresh before retrying."
        },
    )


@app.post("/demo/session/{role}")
async def session(role: str):
    if role not in roles:
        raise HTTPException(400, "Unknown role")
    user = (
        p1(role, "users/me")
        if linked
        else dict(user_id="demo-" + role, role=role, verified_identity=True)
    )
    if user["role"] != role or not user["verified_identity"]:
        raise HTTPException(403)
    return {"token": issue(user["user_id"], role)}


@app.api_route("/{path:path}", methods=["GET", "POST"])
async def route(path: str, request: Request, authorization: str = Header("")):
    try:
        claims = verify(authorization.removeprefix("Bearer "))
    except Exception:
        raise HTTPException(401, "Sign in again to renew your proof.")
    role = claims["role"]
    actor = claims["sub"]

    def require(expected):
        if role != expected:
            raise HTTPException(403, "Role denied")

    if path == "identity":
        return claims
    if path == "loans" and request.method == "GET":
        return [
            l for l in loans.values() if role != "borrower" or l["borrower_id"] == actor
        ]
    parts = path.split("/")
    if parts[0] == "documents" and request.method == "GET":
        for l in loans.values():
            if role == "borrower" and actor != l["borrower_id"]:
                continue
            for doc in l["documents"]:
                if doc["document_id"] == parts[-1]:
                    return Response(
                        retrieve(doc),
                        media_type="application/pdf",
                        headers={
                            "Content-Disposition": "attachment; filename=verified.pdf"
                        },
                    )
        raise HTTPException(404, "Document unavailable")
    if parts[0] != "loans":
        raise HTTPException(404)
    file = None
    data = {}
    if request.method == "POST":
        if path.endswith("/documents/upload"):
            form = await request.form()
            file = form["file"]
            data = {"filename": file.filename}
            content = await file.read(5000001)
        else:
            data = await request.json()
    now = datetime.now(timezone.utc).isoformat()
    if path == "loans":
        require("borrower")
        key = "TL-" + uuid4().hex[:8].upper()
        amount = data.get("requested_amount")
        if (
            not all(
                type(n) == int and 0 < n <= 100000000
                for n in [amount, data.get("monthly_income"), data.get("tenure_months")]
            )
            or data["tenure_months"] > 120
            or not data.get("repayment_history")
        ):
            raise HTTPException(
                422, "Check amount, income, repayment history and term."
            )
        if linked:
            key = p1(role, "loans", data)["loan_id"]
        l = dict(
            loan_id=key,
            borrower_id=actor,
            requested_amount=amount,
            tenure_months=data["tenure_months"],
            monthly_income=data["monthly_income"],
            repayment_history=data["repayment_history"],
            purpose=data.get("purpose"),
            created_at=now,
            status="SUBMITTED",
            balance=amount,
            documents=[],
            document_ids=[],
            document_cids=[],
            events=[],
        )
        action = "apply"
    else:
        key = parts[1]
        if key not in loans:
            raise HTTPException(404, "Unknown loan")
        l = deepcopy(loans[key])
        if role == "borrower" and actor != l["borrower_id"]:
            raise HTTPException(403)
        endpoint = "/".join(parts[2:])
        if request.method == "GET":
            if endpoint == "events":
                return l["events"]
            if endpoint == "verify":
                if request.query_params.get("tamper") == "1":
                    l["events"][0]["actor_id"] = "changed"
                return {"valid": adapter.verify(l["events"])}
            if not endpoint:
                return l
            raise HTTPException(404)
        amount = 0
        if endpoint == "documents/analyze":
            require("borrower")
            if not l["documents"]:
                raise HTTPException(409, "Upload a PDF first")
            return {
                "summary": "PDF stored. Document analysis requires the P2 service.",
                "validation_status": "REVIEW_REQUIRED",
            }
        rules = {
            "documents/upload": ("borrower", "SUBMITTED", "upload"),
            "risk-assessment": ("borrower", "SUBMITTED", "assess"),
            "decision": ("lender", "UNDER_REVIEW", "decision"),
            "accept": ("borrower", "APPROVED", "accept"),
            "fund": ("lender", "ACCEPTED", "fund"),
            "disburse": ("lender", "FUNDED", "disburse"),
            "repayments": ("borrower", "ACTIVE", "repay"),
        }
        if endpoint not in rules:
            raise HTTPException(404)
        expected, state, action = rules[endpoint]
        require(expected)
        if l.get("stage", l["status"]) != state:
            raise HTTPException(409, "This action is blocked at the current stage.")
        if action == "upload":
            try:
                doc = upload(content, file.filename, key, actor)
            except ValueError as e:
                raise HTTPException(422, str(e))
            l["documents"].append(doc)
            l["document_ids"].append(doc["document_id"])
            l["document_cids"].append(doc["cid"])
            data = doc
        if action == "assess":
            if not l["documents"]:
                raise HTTPException(409, "Upload a PDF first")
            l["risk"] = data = (
                p1(role, f"loans/{key}/risk-assessment", {})
                if linked
                else dict(
                    loan_id=key,
                    risk_category="MEDIUM",
                    risk_score=48,
                    model_name="Sample fixture",
                    model_version="demo",
                    top_factors=[],
                    explanation="Example only. Connect P1 for income and repayment history analysis.",
                    disclaimer="No model running in this harness.",
                )
            )
            l["status"] = "UNDER_REVIEW"
        if action == "decision":
            if (
                data.get("decision") not in ["APPROVED", "REJECTED"]
                or not data.get("reason", "").strip()
            ):
                raise HTTPException(422, "Enter a decision and reason.")
            l["status"] = data["decision"]
            l["reason"] = data["reason"]
            action = "approve" if l["status"] == "APPROVED" else "reject"
        if action in ["accept", "fund"]:
            l["stage"] = "ACCEPTED" if action == "accept" else "FUNDED"
        if action == "disburse":
            l.pop("stage")
            l["status"] = "ACTIVE"
        if action == "repay":
            amount = data.get("amount")
            if type(amount) != int or not 0 < amount <= l["balance"]:
                raise HTTPException(422, "Payment exceeds balance or is invalid.")
            l["balance"] -= amount
            if not l["balance"]:
                l["status"] = "CLOSED"
    event = dict(
        event_id=uuid4().hex,
        loan_id=key,
        event_type=action,
        actor_id=actor,
        timestamp=now,
        payload_hash=adapter.digest(data),
        previous_event_hash=l["events"][-1]["event_hash"] if l["events"] else "0" * 64,
    )
    tx = adapter.record(key, action, amount, adapter.digest(event))
    event["chain_tx_hash"] = tx["transaction_hash"]
    event["event_hash"] = adapter.digest(event)
    l["events"].append(event)
    loans[key] = l
    return l
