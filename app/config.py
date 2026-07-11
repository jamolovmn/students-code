from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    GEMINI_API_KEY: str
    GEMINI_MODEL: str = "gemini-2.5-flash"
    LOG_LEVEL: str = "INFO"
    DEFAULT_LANGUAGE: Literal["uz", "ru"] = "uz"
    ENV: str = "development"
    OUTPUTS_DIR: str = "outputs"

    # Code execution via Piston
    PISTON_BASE_URL: str = "http://piston:2000"
    RUN_CODE_ENABLED: bool = True

    # Internal auth — require X-Internal-Secret header on /api/* when set
    INTERNAL_API_SECRET: str = ""


settings = Settings()
