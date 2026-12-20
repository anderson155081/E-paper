from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    cwa_api_key: str = ""
    app_password: str = ""
    device_token: str = ""
    session_secret: str = ""
    data_dir: Path = Path("data")
    poll_seconds: int = 30
    port: int = 8000
