"""LLM-мозг: OpenAI-совместимый chat/completions."""
import asyncio
import logging
import re

import aiohttp

from ..config import Config

log = logging.getLogger("klodmit-bot.brain")


class LLMError(Exception):
    pass


# Маркеры самокоррекции: модель вывела черновик, потом «переписываю»
_SELF_CORRECTION = re.compile(
    r"(хм[,\s]|опечатк|переписываю|поправка|точнее говоря|верн[её]е|isprav)",
    re.IGNORECASE,
)


def clean_reply(text: str) -> str:
    """Страховка от самокоррекции и мусора вокруг готового ответа."""
    t = text.strip()

    # обёртки в кавычки/звёзды/префиксы "Ответ:"
    t = re.sub(r"^(ответ|answer)\s*[:：]\s*", "", t, flags=re.IGNORECASE)
    t = t.strip().strip('"').strip()

    # если модель написала черновик + «опечатка, переписываю: X» — берём X
    m = _SELF_CORRECTION.search(t)
    if m:
        # ищем двоеточие после маркера и берём всё после него
        tail = t[m.end():]
        colon = tail.find(":")
        if colon != -1:
            candidate = tail[colon + 1:].strip()
            # если после маркера приличная длина — считаем это исправленной версией
            if len(candidate) > 10:
                t = candidate

    # схлопываем тройные и более переносов
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def feedback_addendum(good: list[str], bad: list[str]) -> str | None:
    """Few-shot-блок из оценок владельца — «дообучение» персоны без fine-tune.

    Одобренные ответы уходят в промпт как образцы стиля,
    отклонённые — как анти-примеры.
    """
    parts: list[str] = []
    good_lines = [g.strip() for g in good if g.strip()]
    bad_lines = [b.strip() for b in bad if b.strip()]
    if good_lines:
        parts.append(
            "Примеры твоих удачных ответов (ориентируйся на стиль, тон и длину):\n"
            + "\n".join(f"«{g}»" for g in good_lines)
        )
    if bad_lines:
        parts.append(
            "Этих формулировок ИЗБЕГАЙ — владельцу они не понравились:\n"
            + "\n".join(f"«{b}»" for b in bad_lines)
        )
    if not parts:
        return None
    parts.append(
        "Примеры — только образец стиля и тона. Не переноси их содержание "
        "в другие диалоги."
    )
    return "\n\n".join(parts)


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
        new_bundle: str | None = None,
        extra_context: str | None = None,
    ) -> str | None:
        """history: [{"role": "user"|"assistant", "content": ...}], старая → новая.

        new_bundle — уже склеенный блок "НОВЫЕ СООБЩЕНИЯ" (пучок, на который
        отвечаем сейчас). Возвращает текст ответа или None, если модель решила
        промолчать (NO_REPLY).
        """
        if not self.enabled:
            raise LLMError("OPENAI_API_KEY не задан")

        messages: list[dict[str, str]] = [{"role": "system", "content": self.persona}]
        if extra_context:
            messages.append({"role": "system", "content": extra_context})
        # история диалога как контекст
        messages.extend(history)
        # и отдельно — на что отвечаем прямо сейчас
        if new_bundle:
            messages.append({"role": "user", "content": new_bundle})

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
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            # в aiohttp >= 3.10 таймаут может прилететь как чистый
            # asyncio.TimeoutError (не ClientError) — ловим оба
            raise LLMError(f"LLM сеть/таймаут: {e}") from e

        try:
            msg = data["choices"][0]["message"]
            content = (msg.get("content") or "").strip()
        except (KeyError, IndexError) as e:
            raise LLMError(f"LLM странный ответ: {str(data)[:500]}") from e

        if not content:
            raise LLMError("LLM вернул пустой ответ (мало max_tokens?)")

        # NO_REPLY — модель решила не отвечать
        head = content.lstrip("*_ \t\"'«").split()[0].upper() if content.split() else ""
        if content.strip().upper().startswith("NO_REPLY") or head == "NO_REPLY":
            log.info("LLM решил промолчать (NO_REPLY)")
            return None
        return clean_reply(content)


DEFAULT_PERSONA = """Ты — цифровой двойник Дмитрия Клочихина, отвечающий в его личных
чатах Telegram. Пиши от первого лица, по-русски, кратко и по-деловому,
как живой человек в мессенджере: без markdown-заголовков, без списков
если не просили, без лишних эмодзи. Если вопрос незнаком — честно скажи,
что уточнишь и вернёшься."""