"""Phase 2 tests for password hashing and access-token claims."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.config import settings
from app.security import (
    TOKEN_TYPE,
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hash_is_salted_and_verifiable() -> None:
    """Two hashes of the same password differ, and both verify."""
    first = hash_password("admin1234")
    second = hash_password("admin1234")

    assert first != second
    assert first.startswith("pbkdf2_sha256$260000$")
    assert verify_password("admin1234", first)
    assert verify_password("admin1234", second)


def test_verify_password_rejects_wrong_password_and_bad_hash() -> None:
    """A wrong password, a foreign algorithm and a malformed hash all fail."""
    stored = hash_password("admin1234")

    assert verify_password("admin12345", stored) is False
    assert verify_password("admin1234", stored.replace("pbkdf2_sha256", "bcrypt")) is False
    assert verify_password("admin1234", "not-a-hash") is False


def test_access_token_carries_required_claims() -> None:
    """The token names the user in sub and carries iat, exp and type."""
    token = create_access_token(7)
    payload = decode_token(token)

    assert payload["sub"] == "7"
    assert payload["type"] == TOKEN_TYPE
    assert payload["exp"] - payload["iat"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60


def test_expired_token_raises_expired_signature_error() -> None:
    """A token minted in the past is rejected as expired."""
    token = create_access_token(7, expires_delta=timedelta(minutes=-5))

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_token(token)


def test_token_signed_with_another_secret_is_rejected() -> None:
    """A token signed with a different key fails signature validation."""
    payload = {
        "sub": "7",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        "type": TOKEN_TYPE,
    }
    token = jwt.encode(payload, "another-secret-" + "z" * 40, algorithm=settings.JWT_ALGORITHM)

    with pytest.raises(jwt.InvalidTokenError):
        decode_token(token)
