"""Check the running backend's authentication with real and forged tokens.

Needs mock-okta on :9000 and the backend on :8000. To forge tokens it signs with
the mock server's own key, read from mock-okta/var/.
"""

import sys
import time

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

import okta_smoke as okta
from okta_smoke import check

API = "http://localhost:8000/api"


def access_token(http, email):
    verifier, challenge = okta.new_pkce()
    code = okta.get_code(http, challenge, email)
    return okta.exchange(http, code, verifier).json()


def main():
    with httpx.Client(base_url=okta.ISSUER, timeout=10) as http:
        alice = access_token(http, "alice@example.com")
        bob = access_token(http, "bob@example.com")

    with httpx.Client(base_url=API, timeout=15) as api:
        health = api.get("/health")
        check("health needs no token", health.status_code == 200)
        check("health reports ok", health.json()["status"] == "ok")

        me = api.get("/me", headers=okta.bearer(alice["access_token"]))
        check("alice gets /me", me.status_code == 200)
        check("alice is an admin", me.json().get("role") == "admin")
        me = api.get("/me", headers=okta.bearer(bob["access_token"]))
        check("bob is a user", me.json().get("role") == "user")

        def rejected(label, token):
            response = api.get("/me", headers=okta.bearer(token))
            check(f"401 for {label}", response.status_code == 401)

        response = api.get("/me")
        check("401 without a token", response.status_code == 401)

        real = alice["access_token"]
        claims = jwt.decode(real, options={"verify_signature": False})
        kid = jwt.get_unverified_header(real)["kid"]
        signing_key = (okta.ROOT / "mock-okta" / "var" / "private_key.pem").read_bytes()
        other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

        def forge(changes=None, key=signing_key, algorithm="RS256", key_id=kid):
            return jwt.encode(
                {**claims, **(changes or {})}, key, algorithm=algorithm, headers={"kid": key_id}
            )

        check("forged copy of a good token is accepted (control)",
              api.get("/me", headers=okta.bearer(forge())).status_code == 200)
        header, _, signature = real.split(".")
        payload = forge({"groups": ["Admins"], "sub": "00u-bob"}).split(".")[1]
        rejected("an edited payload", f"{header}.{payload}.{signature}")
        rejected("an expired token", forge({"exp": int(time.time()) - 120}))
        rejected("the wrong issuer", forge({"iss": "http://evil.example"}))
        rejected("the wrong audience", forge({"aud": "api://other"}))
        rejected("another key with our kid", forge(key=other_key))
        rejected("an unknown kid", forge(key=other_key, key_id="nope"))
        rejected("HS256", forge(key="x" * 32, algorithm="HS256"))
        rejected("alg=none", forge(key=None, algorithm="none"))
        rejected("an id_token", alice["id_token"])
        rejected("garbage", "not-a-token")

        for origin, allowed in ((okta.ORIGIN, True), ("http://evil.example", False)):
            response = api.get("/health", headers={"Origin": origin})
            got = response.headers.get("access-control-allow-origin") == origin
            check(f"CORS {'allows' if allowed else 'ignores'} {origin}", got is allowed)

    print(f"\n{len(okta.failures)} failed")
    return 1 if okta.failures else 0


if __name__ == "__main__":
    sys.exit(main())
