"""Bearer token authentication against the issuer's published keys."""

from dataclasses import dataclass
from functools import cache

import jwt
from django.conf import settings
from django.contrib.auth.models import User
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import APIException, AuthenticationFailed

from .roles import Role, role_for


@dataclass(frozen=True)
class Identity:
    """What the verified token says about the caller. Available as request.auth."""

    sub: str
    email: str
    name: str
    groups: tuple[str, ...]
    role: Role


class IdentityProviderUnavailable(APIException):
    status_code = 503
    default_detail = "Cannot reach the sign-in server to verify the token."


@cache
def jwks_client():
    # Caches the key set and refetches when a token names an unknown kid.
    return jwt.PyJWKClient(f"{settings.OKTA_ISSUER}/v1/keys", timeout=5)


def verify(token):
    key = jwks_client().get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        key.key,
        # Fixed list: never let the token choose the algorithm.
        algorithms=["RS256"],
        audience=settings.OKTA_AUDIENCE,
        issuer=settings.OKTA_ISSUER,
        leeway=30,
        options={"require": ["exp", "iss", "aud", "sub"]},
    )


def upsert_user(identity):
    user, created = User.objects.get_or_create(username=identity.sub)
    changes = {"email": identity.email, "first_name": identity.name[:150]}
    if created or any(getattr(user, field) != value for field, value in changes.items()):
        for field, value in changes.items():
            setattr(user, field, value)
        if created:
            user.set_unusable_password()
        user.save()
    return user


class OktaJWTAuthentication(BaseAuthentication):
    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Malformed Authorization header.")

        try:
            claims = verify(parts[1].decode("ascii"))
        except jwt.PyJWKClientConnectionError as error:
            raise IdentityProviderUnavailable() from error
        except (jwt.PyJWTError, UnicodeDecodeError) as error:
            raise AuthenticationFailed("Invalid or expired token.") from error

        groups = tuple(claims.get("groups") or ())
        # A real Okta org may leave email and name off the access token.
        identity = Identity(
            sub=claims["sub"],
            email=claims.get("email", ""),
            name=claims.get("name", ""),
            groups=groups,
            role=role_for(groups),
        )
        return upsert_user(identity), identity

    def authenticate_header(self, request):
        # Makes DRF answer 401 rather than 403.
        return "Bearer"
