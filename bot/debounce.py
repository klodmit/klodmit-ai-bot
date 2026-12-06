"""Пер-чаточный дебаунс: копит входящие сообщения и отвечает один раз.

Человек часто шлёт по несколько сообщений подряд ("привет" / "как дела?" /
"чем занимаешься вечером?"). Без дебаунса бот отвечает на каждое — получается
лапша. Здесь: каждое новое сообщение сбрасывает таймер; когда в чате тишина
``debounce_seconds`` — запускается одна генерация ответа на весь накопленный
пучок.
"""
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Awaitable, Callable

log = logging.getLogger("klodmit-bot.debounce")


@dataclass
class _Pending:
    conn_id: str
    chat_id: int
    texts: list[str] = field(default_factory=list)
    task: asyncio.Task | None = None


class Debouncer:
    def __init__(self, seconds: int) -> None:
        self.seconds = seconds
        self._pending: dict[int, _Pending] = {}

    def push(
        self,
        conn_id: str,
        chat_id: int,
        text: str,
        flush: Callable[[_Pending], Awaitable[None]],
    ) -> None:
        """Добавить сообщение и (пере)запустить таймер."""
        p = self._pending.get(chat_id)
        if p is None:
            p = _Pending(conn_id=conn_id, chat_id=chat_id)
            self._pending[chat_id] = p

        p.texts.append(text)
        if p.task and not p.task.done():
            p.task.cancel()
        p.task = asyncio.create_task(self._timer(p, flush))

    async def _timer(self, p: _Pending, flush: Callable[[_Pending], Awaitable[None]]) -> None:
        try:
            await asyncio.sleep(self.seconds)
        except asyncio.CancelledError:
            return  # пришло новое сообщение — перепланируем
        # тишина — пора отвечать
        self._pending.pop(p.chat_id, None)
        await flush(p)


def build_prompt(
    history: list[dict], new_texts: list[str], sender_label: str | None,
) -> tuple[list[dict], str]:
    """Собрать (messages для LLM, описание текущего пучка).

    history — уже сохранённые сообщения (старые + только что пришедшие).
    Свежий пучок (new_texts) — это реплики, на которые нужно ответить прямо
    сейчас; их даём отдельным блоком с пометкой "НОВЫЕ СООБЩЕНИЯ".
    """
    lines = []
    if sender_label:
        lines.append(f"Собеседник: {sender_label}")
    lines.append("")
    lines.append("НОВЫЕ СООБЩЕНИЯ (отвечаете на них одним ответом сейчас):")
    for t in new_texts:
        lines.append(f"— {t}")
    return history, "\n".join(lines)
