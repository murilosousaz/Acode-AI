import pytest
from src.infrastructure.security.auth import (
    InvalidTokenError, create_access_token, decode_access_token, hash_password, verify_password,
)

def test_password_hash_is_salted_and_verifiable():
    one = hash_password("uma-senha-forte-de-teste")
    two = hash_password("uma-senha-forte-de-teste")
    assert one != two
    assert verify_password("uma-senha-forte-de-teste", one)
    assert not verify_password("senha-errada", one)

def test_jwt_roundtrip_and_signature_validation():
    secret = "s" * 48
    token = create_access_token("user-123", secret, 10)
    assert decode_access_token(token, secret) == "user-123"
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, "x" * 48)
    with pytest.raises(InvalidTokenError):
        decode_access_token(token + "x", secret)
