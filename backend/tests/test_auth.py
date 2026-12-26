import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

from app.auth import validate_init_data


def make_init_data(bot_token: str, user: dict, auth_date: int | None = None) -> str:
    pairs = {
        "auth_date": str(auth_date or int(time.time())),
        "query_id": "AAExample",
        "user": json.dumps(user, separators=(",", ":")),
    }
    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(
        secret_key, data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    return urlencode(pairs)


def test_valid_init_data():
    token = "123456:TEST_TOKEN"
    user = {"id": 42, "first_name": "Ada"}
    result = validate_init_data(make_init_data(token, user), token)
    assert result == user


def test_invalid_hash():
    token = "123456:TEST_TOKEN"
    init_data = make_init_data(token, {"id": 42})
    assert validate_init_data(init_data, "other-token") is None


def test_expired_init_data():
    token = "123456:TEST_TOKEN"
    old = int(time.time()) - 8 * 24 * 60 * 60
    init_data = make_init_data(token, {"id": 42}, auth_date=old)
    assert validate_init_data(init_data, token) is None


def test_missing_hash():
    assert validate_init_data("auth_date=1&user=%7B%7D", "token") is None


def test_missing_auth_date_rejected():
    token = "123456:TEST_TOKEN"
    pairs = {
        "query_id": "AAExample",
        "user": json.dumps({"id": 42}, separators=(",", ":")),
    }
    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(
        secret_key, data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    assert validate_init_data(urlencode(pairs), token) is None
