from pathlib import Path

from app.config import Settings


def test_settings_loads_blank_telegram_admin_id(tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "TELEGRAM_ADMIN_ID=\nALLOWED_USER_IDS=\nDATA_SOURCE=fixtures\n",
        encoding="utf-8",
    )
    loaded = Settings(_env_file=env_file)
    assert loaded.telegram_admin_id is None
    assert loaded.allowed_user_id_set == set()
    assert loaded.data_source == "fixtures"
