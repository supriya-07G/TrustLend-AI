from hashlib import sha256
from pathlib import Path
from subprocess import CalledProcessError, run
from datetime import datetime, timezone
from uuid import uuid4


def unixfs(*args, data=b""):
    script = Path(__file__).with_name("unixfs.mjs")
    try:
        return run(
            ["node", str(script), *args],
            input=data,
            cwd=str(script.parent),
            capture_output=True,
            check=True,
            timeout=20,
        ).stdout
    except CalledProcessError as exc:
        err = (exc.stderr or b"").decode("utf-8", errors="replace").strip()
        detail = err[-400:] if err else f"exit status {exc.returncode}"
        raise RuntimeError(f"unixfs.mjs failed ({detail})") from exc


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
