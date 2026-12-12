"""Issuing and reading codes and tokens."""

import hashlib
import secrets
import time
import uuid
from datetime import timedelta

import jwt
from django.conf import settings
from django.utils import timezone

from . import keys
from .models import AuthCode, RefreshToken, RevokedAccessToken

CODE_LIFETIME = timedelta(seconds=60)
ACCESS_TOKEN_SECONDS = 15 * 60
ID_TOKEN_SECONDS = 60 * 60
REFRESH_LIFETIME = timedelta(days=7)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def create_code(user, params, auth_time):
    code = secrets.token_urlsafe(32)
    AuthCode.objects.create(
        code_hash=digest(code),
        sub=user.sub,
        redirect_uri=params["redirect_uri"],
        code_challenge=params["code_challenge"],
        scope=params["scope"],
        nonce=params.get("nonce", ""),
        auth_time=auth_time,
        family=uuid.uuid4(),
        expires_at=timezone.now() + CODE_LIFETIME,
    )
    return code


def pkce_matches(verifier, challenge):
    computed = keys.b64url(hashlib.sha256(verifier.encode()).digest())
    return secrets.compare_digest(computed.encode(), challenge.encode())


def sign(claims):
    return jwt.encode(
        claims, keys.private_key(), algorithm="RS256", headers={"kid": keys.public_jwk()["kid"]}
    )


def profile_claims(user):
    return {
        "email": user.email,
        "name": user.name,
        "preferred_username": user.email,
        "groups": list(user.groups),
    }


def token_response(user, scope, auth_time, family, nonce=""):
    now = int(time.time())
    scopes = scope.split()
    base = {"iss": settings.OKTA_ISSUER, "sub": user.sub, "iat": now, **profile_claims(user)}
    access = {
        **base,
        "aud": settings.OKTA_AUDIENCE,
        "exp": now + ACCESS_TOKEN_SECONDS,
        "jti": str(uuid.uuid4()),
        "cid": settings.OKTA_CLIENT_ID,
        "scp": scopes,
    }
    identity = {
        **base,
        "aud": settings.OKTA_CLIENT_ID,
        "exp": now + ID_TOKEN_SECONDS,
        "jti": str(uuid.uuid4()),
        "auth_time": auth_time,
    }
    if nonce:
        identity["nonce"] = nonce

    body = {
        "token_type": "Bearer",
        "expires_in": ACCESS_TOKEN_SECONDS,
        "access_token": sign(access),
        "id_token": sign(identity),
        "scope": scope,
    }
    if "offline_access" in scopes:
        refresh = secrets.token_urlsafe(32)
        RefreshToken.objects.create(
            token_hash=digest(refresh),
            sub=user.sub,
            scope=scope,
            auth_time=auth_time,
            family=family,
            expires_at=timezone.now() + REFRESH_LIFETIME,
        )
        body["refresh_token"] = refresh
    return body


def revoke_family(family):
    RefreshToken.objects.filter(family=family).update(revoked=True)


def read_token(token, audience, verify_exp=True):
    """Claims of a token this server signed, or None."""
    try:
        return jwt.decode(
            token,
            keys.private_key().public_key(),
            algorithms=["RS256"],
            audience=audience,
            issuer=settings.OKTA_ISSUER,
            options={"verify_exp": verify_exp},
        )
    except jwt.InvalidTokenError:
        return None


def read_access_token(token):
    """Claims of a valid, unrevoked access token, or None."""
    claims = read_token(token, settings.OKTA_AUDIENCE)
    if claims is None or RevokedAccessToken.objects.filter(jti=claims["jti"]).exists():
        return None
    return claims
