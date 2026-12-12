"""OIDC / OAuth2 endpoints shaped like Okta's /oauth2/default/v1/ ones."""

import re
import secrets
import time
from urllib.parse import urlencode, urlsplit, urlunsplit

from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import keys as signing_keys
from . import tokens
from .models import AuthCode, RefreshToken, RevokedAccessToken
from .users import BY_EMAIL, BY_SUB, USERS

SCOPES = ("openid", "profile", "email", "groups", "offline_access")
# base64url of a SHA-256 digest
CHALLENGE_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


def oauth_error(error, description, status=400):
    response = JsonResponse({"error": error, "error_description": description}, status=status)
    response["Cache-Control"] = "no-store"
    return response


def with_query(url, params):
    parts = urlsplit(url)
    query = "&".join(filter(None, [parts.query, urlencode(params)]))
    return urlunsplit(parts._replace(query=query))


def error_page(request, message):
    return render(request, "error.html", {"message": message}, status=400)


@require_GET
def discovery(request):
    base = f"{settings.OKTA_ISSUER}/v1"
    return JsonResponse(
        {
            "issuer": settings.OKTA_ISSUER,
            "authorization_endpoint": f"{base}/authorize",
            "token_endpoint": f"{base}/token",
            "userinfo_endpoint": f"{base}/userinfo",
            "jwks_uri": f"{base}/keys",
            "end_session_endpoint": f"{base}/logout",
            "revocation_endpoint": f"{base}/revoke",
            "introspection_endpoint": f"{base}/introspect",
            "response_types_supported": ["code"],
            "response_modes_supported": ["query"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "subject_types_supported": ["public"],
            "id_token_signing_alg_values_supported": ["RS256"],
            "scopes_supported": list(SCOPES),
            "token_endpoint_auth_methods_supported": ["none"],
            "code_challenge_methods_supported": ["S256"],
            "claims_supported": [
                "iss", "sub", "aud", "exp", "iat", "email", "name", "preferred_username", "groups",
            ],
        }
    )


@require_GET
def keys(request):
    return JsonResponse({"keys": [signing_keys.public_jwk()]})


def authorize_problem(params):
    """An (error, description) pair to send back to the app, or None."""
    scopes = params.get("scope", "").split()
    if params.get("response_type") != "code":
        return "unsupported_response_type", "Only response_type=code is supported."
    if "openid" not in scopes or not set(scopes) <= set(SCOPES):
        return "invalid_scope", "Scope must include openid and use only supported scopes."
    if params.get("code_challenge_method") != "S256":
        return "invalid_request", "PKCE with code_challenge_method=S256 is required."
    if not CHALLENGE_PATTERN.fullmatch(params.get("code_challenge", "")):
        return "invalid_request", "code_challenge is missing or malformed."
    return None


@require_http_methods(["GET", "POST"])
def authorize(request):
    params = request.GET
    # Never redirect to an address that isn't registered.
    if params.get("client_id") != settings.OKTA_CLIENT_ID:
        return error_page(request, "Unknown client_id.")
    redirect_uri = params.get("redirect_uri")
    if redirect_uri not in settings.OKTA_REDIRECT_URIS:
        return error_page(request, "redirect_uri is not registered for this app.")

    def back_to_app(result):
        if "state" in params:
            result["state"] = params["state"]
        return HttpResponseRedirect(with_query(redirect_uri, result))

    def fail(error, description):
        return back_to_app({"error": error, "error_description": description})

    problem = authorize_problem(params)
    if problem:
        return fail(*problem)

    prompt = params.get("prompt")
    message = ""
    if request.method == "POST":
        user = BY_EMAIL.get(request.POST.get("username", "").strip().lower())
        password = request.POST.get("password", "")
        password_ok = bool(settings.DEV_PASSWORD) and secrets.compare_digest(
            password.encode(), settings.DEV_PASSWORD.encode()
        )
        if user and password_ok:
            request.session.cycle_key()
            request.session["sub"] = user.sub
            request.session["auth_time"] = int(time.time())
            return back_to_app(
                {"code": tokens.create_code(user, params, request.session["auth_time"])}
            )
        message = "Wrong email or password."
    else:
        user = BY_SUB.get(request.session.get("sub"))
        if user and prompt != "login":
            return back_to_app(
                {"code": tokens.create_code(user, params, request.session["auth_time"])}
            )
        if prompt == "none":
            return fail("login_required", "There is no active session.")

    return render(request, "login.html", {"users": USERS, "message": message})


@csrf_exempt
@require_POST
def token(request):
    if request.POST.get("client_id") != settings.OKTA_CLIENT_ID:
        return oauth_error("invalid_client", "Unknown client_id.", status=401)

    grant = request.POST.get("grant_type")
    if grant == "authorization_code":
        response = exchange_code(request.POST)
    elif grant == "refresh_token":
        response = refresh(request.POST)
    else:
        response = oauth_error("unsupported_grant_type", "Unsupported grant_type.")
    response["Cache-Control"] = "no-store"
    return response


def exchange_code(data):
    invalid = oauth_error("invalid_grant", "The authorization code is invalid or has expired.")
    code = AuthCode.objects.filter(code_hash=tokens.digest(data.get("code", ""))).first()
    if code is None:
        return invalid
    # The conditional update makes the code single-use even under concurrent requests.
    if not AuthCode.objects.filter(pk=code.pk, used=False).update(used=True):
        # A replayed code may have been stolen, so drop what it already produced.
        tokens.revoke_family(code.family)
        return invalid
    if (
        code.expires_at <= timezone.now()
        or data.get("redirect_uri") != code.redirect_uri
        or not tokens.pkce_matches(data.get("code_verifier", ""), code.code_challenge)
    ):
        return invalid
    return JsonResponse(
        tokens.token_response(
            BY_SUB[code.sub], code.scope, code.auth_time, code.family, code.nonce
        )
    )


def refresh(data):
    invalid = oauth_error("invalid_grant", "The refresh token is invalid or has expired.")
    old = RefreshToken.objects.filter(
        token_hash=tokens.digest(data.get("refresh_token", ""))
    ).first()
    if old is None:
        return invalid
    # Rotation: each refresh token works once. Reusing one revokes its whole family.
    if not RefreshToken.objects.filter(pk=old.pk, revoked=False).update(revoked=True):
        tokens.revoke_family(old.family)
        return invalid
    if old.expires_at <= timezone.now():
        return invalid
    return JsonResponse(
        tokens.token_response(BY_SUB[old.sub], old.scope, old.auth_time, old.family)
    )


@csrf_exempt
@require_http_methods(["GET", "POST"])
def userinfo(request):
    scheme, _, value = request.headers.get("Authorization", "").partition(" ")
    claims = tokens.read_access_token(value) if scheme.lower() == "bearer" else None
    if claims is None:
        response = oauth_error("invalid_token", "The access token is invalid.", status=401)
        response["WWW-Authenticate"] = 'Bearer error="invalid_token"'
        return response

    scopes = claims["scp"]
    body = {"sub": claims["sub"]}
    for scope, names in (
        ("profile", ("name", "preferred_username")),
        ("email", ("email",)),
        ("groups", ("groups",)),
    ):
        if scope in scopes:
            body.update({name: claims[name] for name in names})
    return JsonResponse(body)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def logout(request):
    params = request.POST if request.method == "POST" else request.GET
    hint = params.get("id_token_hint")
    # An expired id_token is still good enough to say who is signing out.
    if hint and tokens.read_token(hint, settings.OKTA_CLIENT_ID, verify_exp=False) is None:
        return error_page(request, "id_token_hint is not valid.")

    target = params.get("post_logout_redirect_uri")
    if target:
        if target not in settings.OKTA_POST_LOGOUT_REDIRECT_URIS:
            return error_page(request, "post_logout_redirect_uri is not registered for this app.")
        if not hint and params.get("client_id") != settings.OKTA_CLIENT_ID:
            return error_page(request, "id_token_hint or client_id is required.")

    request.session.flush()
    if not target:
        return HttpResponse("Signed out of mock Okta.")
    state = params.get("state")
    return HttpResponseRedirect(with_query(target, {"state": state}) if state else target)


@csrf_exempt
@require_POST
def revoke(request):
    if request.POST.get("client_id") != settings.OKTA_CLIENT_ID:
        return oauth_error("invalid_client", "Unknown client_id.", status=401)
    value = request.POST.get("token", "")
    stored = RefreshToken.objects.filter(token_hash=tokens.digest(value)).first()
    if stored:
        tokens.revoke_family(stored.family)
    else:
        claims = tokens.read_access_token(value)
        if claims:
            RevokedAccessToken.objects.get_or_create(jti=claims["jti"])
    # RFC 7009: succeed even when the token is unknown.
    response = HttpResponse()
    # Like Okta: an empty reply has no type. oidc-client-ts rejects one labelled text/html.
    del response["Content-Type"]
    return response


@csrf_exempt
@require_POST
def introspect(request):
    if request.POST.get("client_id") != settings.OKTA_CLIENT_ID:
        return oauth_error("invalid_client", "Unknown client_id.", status=401)
    value = request.POST.get("token", "")
    claims = tokens.read_access_token(value)
    if claims:
        return JsonResponse(
            {**claims, "active": True, "scope": " ".join(claims["scp"]), "token_type": "Bearer"}
        )
    stored = RefreshToken.objects.filter(
        token_hash=tokens.digest(value), revoked=False, expires_at__gt=timezone.now()
    ).first()
    if stored:
        return JsonResponse(
            {
                "active": True,
                "sub": stored.sub,
                "scope": stored.scope,
                "client_id": settings.OKTA_CLIENT_ID,
                "exp": int(stored.expires_at.timestamp()),
                "token_type": "refresh_token",
            }
        )
    return JsonResponse({"active": False})
