from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Config:
    bot_token: str
    db_path: str
    persona_path: str
    owner_id: int | None
    # LLM brain (OpenAI-совместимый API)
    openai_api_key: str | None
    openai_base_url: str
    openai_model: str
    llm_temperature: float
    llm_max_tokens: int
    llm_timeout: int
    # Поведение
    default_mode: str  # auto | manual
    history_limit: int
    # Дебаунс: копить сообщения в чате и отвечать один раз
    debounce_seconds: int
    # Сколько последних сообщений истории передавать в LLM
    context_limit: int

    @property
    def llm_enabled(self) -> bool:
        return bool(self.openai_api_key)

    @classmethod
    def from_env(cls) -> "Config":
        token = os.environ.get("BOT_TOKEN", "")
        if not token:
            raise SystemExit("BOT_TOKEN не задан (env или .env)")

        owner_raw = os.environ.get("OWNER_ID", "").strip()
        owner_id = int(owner_raw) if owner_raw else None

        return cls(
            bot_token=token,
            db_path=os.environ.get("DB_PATH", "data/bot.db"),
            persona_path=os.environ.get("PERSONA_PATH", "persona.md"),
            owner_id=owner_id,
            openai_api_key=os.environ.get("OPENAI_API_KEY") or None,
            openai_base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            openai_model=os.environ.get("OPENAI_MODEL", "qwen4-35b-a3b-ud-q4_k_xl"),
            llm_temperature=float(os.environ.get("LLM_TEMPERATURE", "0.7")),
            llm_max_tokens=int(os.environ.get("LLM_MAX_TOKENS", "2000")),
            llm_timeout=int(os.environ.get("LLM_TIMEOUT", "60")),
            default_mode=os.environ.get("MODE", "auto").lower(),
            history_limit=int(os.environ.get("HISTORY_LIMIT", "30")),
            debounce_seconds=int(os.environ.get("DEBOUNCE_SECONDS", "8")),
            context_limit=int(os.environ.get("CONTEXT_LIMIT", "24")),
        )
