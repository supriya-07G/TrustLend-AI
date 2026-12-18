"""Local issuer only. P1 supplies authenticated subjects in integrated mode."""

import json, time, uuid
from base64 import urlsafe_b64encode as encode, urlsafe_b64decode as decode
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

issuer = Ed25519PrivateKey.generate()


def issue(subject, role, ttl_seconds=3600, **extra):
    """Sign a credential. Extra claims (inst, perms, name, email) are optional and additive."""
    claims = dict(sub=subject, role=role, exp=int(time.time()) + ttl_seconds)
    claims.update(iat=int(time.time()), jti=uuid.uuid4().hex)
    claims.update({k: v for k, v in extra.items() if v is not None})
    data = json.dumps(claims).encode()
    return encode(data + issuer.sign(data)).decode()


def verify(token):
    raw = decode(token)
    issuer.public_key().verify(raw[-64:], raw[:-64])
    claims = json.loads(raw[:-64])
    if claims["exp"] <= time.time():
        raise ValueError("expired")
    return claims
