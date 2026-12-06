"""LLM-мозг: OpenAI-совместимый chat/completions."""
import logging

import aiohttp

from ..config import Config

log = logging.getLogger("klodmit-bot.brain")


class LLMError(Exception):
    pass


class LLMBrain:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self._persona: str | None = None

    @property
    def persona(self) -> str:
        if self._persona is None:
            try:
                with open(self.cfg.persona_path, encoding="utf-8") as f:
                    self._persona = f.read().strip()
            except OSError:
                log.warning("persona.md не найден — дефолтная персона")
                self._persona = DEFAULT_PERSONA
        return self._persona

    @property
    def enabled(self) -> bool:
        return self.cfg.llm_enabled

    async def reply(
        self,
        history: list[dict[str, str]],
        extra_context: str | None = None,
    ) -> str:
        """history: [{"role": "user"|"assistant", "content": ...}], старая → новая."""
        if not self.enabled:
            raise LLMError("OPENAI_API_KEY не задан")

        messages: list[dict[str, str]] = [{"role": "system", "content": self.persona}]
        if extra_context:
            messages.append({"role": "system", "content": extra_context})
        messages.extend(history)

        url = f"{self.cfg.openai_base_url}/chat/completions"
        payload = {
            "model": self.cfg.openai_model,
            "messages": messages,
            "temperature": self.cfg.llm_temperature,
            "max_tokens": self.cfg.llm_max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self.cfg.openai_api_key}",
            "Content-Type": "application/json",
        }
        timeout = aiohttp.ClientTimeout(total=self.cfg.llm_timeout)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, json=payload, headers=headers) as resp:
                    if resp.status != 200:
                        body = await resp.text()
                        raise LLMError(f"LLM HTTP {resp.status}: {body[:500]}")
                    data = await resp.json(content_type=None)
        except aiohttp.ClientError as e:
            raise LLMError(f"LLM сеть: {e}") from e

        try:
            content = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError) as e:
            raise LLMError(f"LLM странный ответ: {str(data)[:500]}") from e
        content = content.strip()
        if not content:
            raise LLMError("LLM вернул пустой ответ")
        return content


DEFAULT_PERSONA = """Ты — цифровой двойник Дмитрия Клочихина, отвечающий в его личных
чатах Telegram. Пиши от первого лица, по-русски, кратко и по-деловому,
как живой человек в мессенджере: без markdown-заголовков, без списков
если не просили, без лишних эмодзи. Если вопрос незнаком — честно скажи,
что уточнишь и вернёшься."""