"""Local issuer only. P1 supplies authenticated subjects in integrated mode."""

import json, time
from base64 import urlsafe_b64encode as encode, urlsafe_b64decode as decode
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

issuer = Ed25519PrivateKey.generate()


def issue(subject, role):
    data = json.dumps(
        dict(sub=subject, role=role, exp=int(time.time()) + 3600)
    ).encode()
    return encode(data + issuer.sign(data)).decode()


def verify(token):
    raw = decode(token)
    issuer.public_key().verify(raw[-64:], raw[:-64])
    claims = json.loads(raw[:-64])
    if claims["exp"] <= time.time():
        raise ValueError("expired")
    return claims
