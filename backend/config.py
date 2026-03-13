from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from pathlib import Path


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TG_", env_file=".env")

    app_name: str = "Ticket-Got"
    debug: bool = False

    browser_headless: bool = False
    browser_slow_mo: int = 0
    browser_timeout: int = 30000

    captcha_max_retries: int = 5
    captcha_confidence_threshold: float = 0.6

    retry_max_attempts: int = 100
    retry_base_delay: float = 0.5
    retry_max_delay: float = 5.0
    retry_jitter: float = 0.3

    human_min_typing_delay: float = 0.05
    human_max_typing_delay: float = 0.15
    human_min_click_delay: float = 0.3
    human_max_click_delay: float = 1.5
    human_min_page_delay: float = 0.8
    human_max_page_delay: float = 2.0

    data_dir: Path = Field(default_factory=lambda: Path(__file__).parent / "data")

    host: str = "127.0.0.1"
    port: int = 8000


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
