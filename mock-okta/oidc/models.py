"""Codes and tokens are stored as SHA-256 hashes, never as issued."""

from django.db import models


class AuthCode(models.Model):
    code_hash = models.CharField(max_length=64, primary_key=True)
    sub = models.CharField(max_length=64)
    redirect_uri = models.TextField()
    code_challenge = models.CharField(max_length=128)
    scope = models.TextField()
    nonce = models.TextField(blank=True)
    auth_time = models.BigIntegerField()
    # Refresh tokens that come from this code share this family.
    family = models.UUIDField()
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)


class RefreshToken(models.Model):
    token_hash = models.CharField(max_length=64, primary_key=True)
    sub = models.CharField(max_length=64)
    scope = models.TextField()
    auth_time = models.BigIntegerField()
    family = models.UUIDField(db_index=True)
    expires_at = models.DateTimeField()
    # Set when the token is rotated or revoked.
    revoked = models.BooleanField(default=False)


class RevokedAccessToken(models.Model):
    jti = models.CharField(max_length=64, primary_key=True)
