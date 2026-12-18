from hashlib import sha256
from pathlib import Path
from subprocess import run
from datetime import datetime, timezone
from uuid import uuid4


def unixfs(*args, data=b""):
    script = Path(__file__).with_name("unixfs.mjs")
    return run(
        ["node", script, *args], input=data, capture_output=True, check=True, timeout=20
    ).stdout


def upload(data, filename, loan_id, actor):
    if len(data) > 5000000 or not data.startswith(b"%PDF-"):
        raise ValueError("Choose a sample PDF under 5 MB.")
    return dict(
        loan_id=loan_id,
        document_id=uuid4().hex,
        document_type="supporting",
        cid=unixfs(data=data).decode().strip(),
        content_hash=sha256(data).hexdigest(),
        filename=filename,
        uploaded_by=actor,
        uploaded_at=datetime.now(timezone.utc).isoformat(),
    )


def retrieve(ref):
    data = unixfs(ref["cid"])
    if sha256(data).hexdigest() != ref["content_hash"]:
        raise ValueError("Document hash mismatch")
    return data
