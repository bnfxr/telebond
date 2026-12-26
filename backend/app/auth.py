from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Annotated
from urllib.parse import parse_qsl

from fastapi import Header, HTTPException, status

from .config import settings

MAX_AUTH_AGE_SECONDS = 7 * 24 * 60 * 60


def validate_init_data(init_data: str, bot_token: str) -> dict | None:
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    except ValueError:
        return None
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        return None

    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calculated = hmac.new(
        secret_key, data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(calculated, received_hash):
        return None

    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError:
        return None
    if auth_date <= 0 or time.time() - auth_date > MAX_AUTH_AGE_SECONDS:
        return None

    try:
        user = json.loads(pairs.get("user", "{}"))
    except json.JSONDecodeError:
        return None
    return user if isinstance(user, dict) else None


def telegram_user(
    x_telegram_init_data: Annotated[str | None, Header()] = None,
) -> dict:
    # Local development: no bot token configured means auth is disabled.
    if not settings.telegram_bot_token:
        return {"id": 0, "username": "dev"}

    if not x_telegram_init_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Telegram initData",
        )

    user = validate_init_data(x_telegram_init_data, settings.telegram_bot_token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Telegram initData",
        )

    allowed = settings.allowed_user_id_set
    user_id = user.get("id")
    if allowed and user_id not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Telegram user is not allowed",
        )
    return user
