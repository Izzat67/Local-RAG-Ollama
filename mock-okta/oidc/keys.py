"""The RS256 signing key, generated once and kept in var/."""

import base64
import hashlib
import json
from functools import cache

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from jwt.algorithms import RSAAlgorithm


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@cache
def private_key():
    path = settings.VAR_DIR / "private_key.pem"
    if not path.exists():
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        try:
            # "x" fails if another process created it first; we then read theirs.
            with path.open("xb") as file:
                file.write(pem)
        except FileExistsError:
            pass
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


@cache
def public_jwk():
    jwk = RSAAlgorithm.to_jwk(private_key().public_key(), as_dict=True)
    # The kid is the key's RFC 7638 thumbprint, so a new key gets a new kid.
    thumbprint = json.dumps(
        {"e": jwk["e"], "kty": "RSA", "n": jwk["n"]}, separators=(",", ":")
    )
    kid = b64url(hashlib.sha256(thumbprint.encode()).digest())
    return {"kty": "RSA", "use": "sig", "alg": "RS256", "kid": kid, "n": jwk["n"], "e": jwk["e"]}
