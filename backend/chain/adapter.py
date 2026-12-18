import json
from hashlib import sha256
from pathlib import Path
from web3 import Web3


def digest(data):
    return sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def contract():
    w = Web3(Web3.HTTPProvider("http://127.0.0.1:8545"))
    if w.eth.chain_id != 31337:
        raise ValueError("Use local Hardhat only")
    spec = json.loads(
        (
            Path(__file__).resolve().parents[2] / "blockchain/deployment.local.json"
        ).read_text()
    )
    c = w.eth.contract(**spec)
    if not w.eth.get_code(c.address):
        raise ValueError("Redeploy Lending on the local node")
    return w, c


def record(loan_id, action, amount, proof):
    w, c = contract()
    f = c.functions
    key = w.keccak(text=loan_id)
    p = bytes.fromhex(proof)
    stages = {
        "assess": 2,
        "approve": 3,
        "reject": 4,
        "accept": 5,
        "fund": 6,
        "disburse": 7,
    }
    if action == "apply":
        call = f.applyFor(key, amount, p)
    elif action == "upload":
        call = f.document(key, p)
    elif action == "repay":
        call = f.repay(key, amount, p)
    else:
        call = f.advance(key, stages[action], p)
    borrower = action in ("apply", "upload", "accept", "repay")
    tx = call.transact({"from": w.eth.accounts[int(borrower)]})
    receipt = w.eth.wait_for_transaction_receipt(tx, timeout=15)
    if receipt.status != 1:
        raise ValueError("Contract rejected action")
    return dict(
        success=True,
        action=action,
        loan_id=loan_id,
        transaction_hash=w.to_hex(tx),
        contract_address=c.address,
        block_number=receipt.blockNumber,
        error_code=None,
        message="Confirmed",
    )


def verify(events):
    prev = "0" * 64
    for event in events:
        body = {k: v for k, v in event.items() if k != "event_hash"}
        if body["previous_event_hash"] != prev or digest(body) != event["event_hash"]:
            return False
        prev = event["event_hash"]
    w, c = contract()
    logs = c.events.Recorded.get_logs(
        from_block=0, argument_filters={"id": w.keccak(text=events[0]["loan_id"])}
    )
    if len(logs) != len(events):
        return False
    for log, event in zip(logs, events):
        original = {
            k: v for k, v in event.items() if k not in ("event_hash", "chain_tx_hash")
        }
        if w.to_hex(log.transactionHash) != event[
            "chain_tx_hash"
        ] or log.args.proof.hex() != digest(original):
            return False
    return True
