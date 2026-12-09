import os
import re
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database: Path
    encryption_key: str
    admin_password_hash: str
    admin_username: str = "egor"
    public_url: str = "https://holkins.ru"
    origins: tuple[str, ...] = ("https://holkins.ru", "https://www.holkins.ru")
    secure_cookies: bool = True
    trust_proxy: bool = False
    openrouter_key: str = ""
    model_proxy: str = ""
    telegram_token: str = ""
    telegram_chat_id: str = ""
    model: str = "openai/gpt-5.4-mini"
    temperature: float | None = None
    reasoning: str = "low"
    max_output_tokens: int = 1500
    input_price_per_million: float = 0.75
    output_price_per_million: float = 4.5
    daily_micros: int = 1_000_000
    monthly_micros: int = 10_000_000
    session_micros: int = 100_000
    total_micros: int | None = None  # Persistent all-time ceiling for isolated experiments.
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"
    trace_environment: str = "production"
    trace_content: bool = False
    retention_days: int = 180
    session_idle_seconds: int = 7200
    session_max_seconds: int = 86400
    workers_enabled: bool = True

    def __post_init__(self):
        if self.telegram_chat_id and not re.fullmatch(r"-?\d{1,20}", self.telegram_chat_id):
            raise ValueError("TELEGRAM_CHAT_ID must be numeric")
        if min(self.daily_micros, self.monthly_micros, self.session_micros) < 0:
            raise ValueError("Budget limits must not be negative")
        if self.total_micros is not None and self.total_micros < 0:
            raise ValueError("Total budget must not be negative")
        if any(not math.isfinite(p) or p <= 0 for p in (self.input_price_per_million, self.output_price_per_million)):
            raise ValueError("Model price ceilings must be finite and positive")
        if self.temperature is not None and (not math.isfinite(self.temperature) or not 0 <= self.temperature <= 2):
            raise ValueError("Temperature must be between 0 and 2")
        if self.reasoning not in ("off", "omit", "minimal", "low") or not 500 <= self.max_output_tokens <= 3000:
            raise ValueError("Unsupported reasoning or output limit")

    @classmethod
    def from_env(cls):
        environment = os.getenv("ASSISTANT_ENV", "production")
        if environment not in ("production", "development"):
            raise ValueError("ASSISTANT_ENV must be production or development")
        production = environment == "production"
        model = os.getenv("ASSISTANT_MODEL", "openai/gpt-5.4-mini")
        legacy = model == "google/gemini-2.5-flash-lite"
        default_temperature = "0.2" if legacy else "omit"
        temperature = os.getenv("ASSISTANT_TEMPERATURE", default_temperature)
        key = os.environ.get("ASSISTANT_ENCRYPTION_KEY", "")
        password_hash = os.environ.get("ASSISTANT_ADMIN_PASSWORD_HASH", "")
        if not key or not password_hash:
            raise ValueError("Configure ASSISTANT_ENCRYPTION_KEY and ASSISTANT_ADMIN_PASSWORD_HASH")
        return cls(
            database=Path(os.getenv("ASSISTANT_DATABASE", "/data/assistant.sqlite3")),
            encryption_key=key,
            admin_password_hash=password_hash,
            admin_username=os.getenv("ASSISTANT_ADMIN_USERNAME", "egor"),
            public_url=os.getenv("ASSISTANT_PUBLIC_URL", "https://holkins.ru").rstrip("/"),
            origins=tuple(value.strip() for value in os.getenv("ASSISTANT_ORIGINS", "https://holkins.ru,https://www.holkins.ru").split(",")),
            secure_cookies=production,
            trust_proxy=os.getenv("ASSISTANT_TRUST_PROXY", "0") == "1",
            openrouter_key=os.getenv("OPENROUTER_API_KEY", ""),
            model_proxy=os.getenv("ASSISTANT_MODEL_PROXY", ""),
            telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
            model=model,
            temperature=float(temperature) if temperature != "omit" else None,
            reasoning=os.getenv("ASSISTANT_REASONING", "off" if legacy else "low"),
            max_output_tokens=int(os.getenv("ASSISTANT_MAX_OUTPUT_TOKENS", "1000" if legacy else "1500")),
            input_price_per_million=float(os.getenv("ASSISTANT_INPUT_PRICE", "0.1" if legacy else "0.75")),
            output_price_per_million=float(os.getenv("ASSISTANT_OUTPUT_PRICE", "0.4" if legacy else "4.5")),
            daily_micros=int(os.getenv("ASSISTANT_DAILY_MICROS", "1000000")),
            monthly_micros=int(os.getenv("ASSISTANT_MONTHLY_MICROS", "10000000")),
            session_micros=int(os.getenv("ASSISTANT_SESSION_MICROS", "100000")),
            langfuse_public_key=os.getenv("LANGFUSE_PUBLIC_KEY", ""),
            langfuse_secret_key=os.getenv("LANGFUSE_SECRET_KEY", ""),
            langfuse_base_url=os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com"),
            trace_environment=os.getenv("LANGFUSE_TRACING_ENVIRONMENT", environment),
            trace_content=os.getenv("ASSISTANT_TRACE_CONTENT", "0") == "1",
        )
