"""Пер-чаточный дебаунс: копит входящие сообщения и отвечает один раз.

Человек часто шлёт по несколько сообщений подряд ("привет" / "как дела?" /
"чем занимаешься вечером?"). Без дебаунса бот отвечает на каждое — получается
лапша. Здесь: каждое новое сообщение сбрасывает таймер; когда в чате тишина
``debounce_seconds`` — запускается одна генерация ответа на весь накопленный
пучок.

Важно про генерацию: она долгая (десятки секунд). Если новое сообщение
приходит, пока модель уже генерит ответ этому чату, — генерация отменяется,
а её сообщения переносятся в новый пучок вместе со свежими. Итог: один ответ
на «бит диалога», а не по одному на сообщение, и без параллельных генераций
(которые роняли эндпоинт в 429 "Model is busy").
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
    flushing: bool = False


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
        """Добавить сообщение и (пере)запустить таймер.

        Если для чата шла генерация — она отменяется вместе со своим
        таймер-таском, а тексты уже лежат в p.texts и попадут в новый пучок.
        """
        p = self._pending.get(chat_id)
        if p is None:
            p = _Pending(conn_id=conn_id, chat_id=chat_id)
            self._pending[chat_id] = p

        p.texts.append(text)
        if p.task and not p.task.done():
            p.task.cancel()  # таймер ИЛИ идущая генерация — один и тот же таск
        p.task = asyncio.create_task(self._timer(p, flush))

    async def _timer(self, p: _Pending, flush: Callable[[_Pending], Awaitable[None]]) -> None:
        try:
            await asyncio.sleep(self.seconds)
        except asyncio.CancelledError:
            return  # пришло новое сообщение — перепланируем (тексты сохранены)

        # тишина — пора отвечать; генерация идёт внутри этого же таска,
        # поэтому её можно отменить при следующем сообщении
        p.flushing = True
        try:
            await flush(p)
        except asyncio.CancelledError:
            log.info(
                "Чат %s: генерация отменена новым сообщением — "
                "объединяем в следующий пучок", p.chat_id,
            )
            raise
        except Exception:  # noqa: BLE001
            # раньше сюда летел «Task exception was never retrieved»
            # и ответ терялся без следа
            log.exception("Чат %s: ошибка при генерации ответа", p.chat_id)
        finally:
            p.flushing = False
            # убираем из очереди, только если за время генерации
            # не пришло новое сообщение (тогда новый таск уже другой)
            cur = asyncio.current_task()
            if self._pending.get(p.chat_id) is p and p.task is cur:
                self._pending.pop(p.chat_id, None)
