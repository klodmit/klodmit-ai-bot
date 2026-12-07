"""Команды владельца и ручной режим (ответ на форвард = ответ собеседнику)."""
import html
import logging

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from ..config import Config
from ..storage import Storage
from .business import get_mode, resolve_owner_id

log = logging.getLogger("klodmit-bot.owner")
router = Router(name="owner")


async def is_owner(user_id: int, storage: Storage, cfg: Config) -> bool:
    owner_id = await resolve_owner_id(storage, cfg)
    return owner_id is not None and owner_id == user_id


async def _find_chat(storage: Storage, chat_id: int):
    for c in await storage.all_chats():
        if c["chat_id"] == chat_id:
            return c
    return None


async def _resolve_chat(arg: str | None, storage: Storage) -> int | None:
    if arg:
        try:
            return int(arg.strip())
        except ValueError:
            return None
    chats = await storage.all_chats()
    return chats[0]["chat_id"] if chats else None


# --------------------------------------------------------------- команды

@router.message(Command("start"))
@router.message(Command("help"))
async def cmd_start(message: Message, cfg: Config, storage: Storage) -> None:
    if not await is_owner(message.from_user.id, storage, cfg):
        await message.answer(
            "🤖 Я отвечаю от имени Дмитрия Клочихина в его личных чатах.\n\n"
            "Подключить меня: Настройки → Автоматизация чатов → добавить бота."
        )
        return
    await message.answer(
        "🤖 <b>Klodmit AI Bot</b>\n\n"
        "Я отвечаю в личных чатах Дмитрия от его имени "
        "(Telegram → Автоматизация чатов).\n\n"
        "<b>Режимы:</b>\n"
        "• auto — отвечаю сам (нужен LLM-ключ)\n"
        "• manual — пересылаю тебе, ты отвечаешь на форвард\n\n"
        "<b>Команды:</b>\n"
        "/status — состояние\n"
        "/chats — список чатов\n"
        "/pause &lt;chat_id&gt; — пауза для чата\n"
        "/resume &lt;chat_id&gt; — возобновить\n"
        "/mode auto|manual — глобальный режим\n"
        "/forget [chat_id] — очистить историю\n"
        "/learn — статистика самообучения персоны\n\n"
        "В ручном режиме: <b>ответь на форвард</b> — сообщение уйдёт "
        "собеседнику от имени Дмитрия.\n\n"
        "После каждого авто-ответа тебе приходит его копия с кнопками "
        "«норм / нет / вариант» — оценки настраивают модель под твой стиль."
    )


@router.message(Command("status"))
async def cmd_status(message: Message, cfg: Config, storage: Storage) -> None:
    if not await is_owner(message.from_user.id, storage, cfg):
        return
    conns = await storage.all_connections()
    chats = await storage.all_chats()
    mode = await get_mode(cfg, storage)
    llm = f"✅ {cfg.openai_model}" if cfg.llm_enabled else "❌ нет ключа → фактически manual"
    active = sum(1 for c in chats if c["state"] == "active")
    lines = [
        "📊 <b>Статус</b>",
        f"• Режим: <b>{mode}</b>",
        f"• LLM: {llm}",
        f"• Подключений: {len(conns)}",
        f"• Чатов: {len(chats)} (активных {active}, на паузе {len(chats) - active})",
    ]
    await message.answer("\n".join(lines))


@router.message(Command("chats"))
async def cmd_chats(message: Message, cfg: Config, storage: Storage) -> None:
    if not await is_owner(message.from_user.id, storage, cfg):
        return
    chats = await storage.all_chats()
    if not chats:
        await message.answer("Чатов пока нет.")
        return
    lines = ["🗂 <b>Чаты</b> (/pause /resume /forget принимают id):"]
    for c in chats[:30]:
        name = html.escape(c["counterpart_name"] or "?")
        uname = f"@{c['counterpart_username']}" if c["counterpart_username"] else "—"
        state = "⏸" if c["state"] == "paused" else "▶️"
        lines.append(f"{state} <code>{c['chat_id']}</code> · {name} ({uname})")
    await message.answer("\n".join(lines))


@router.message(Command("pause"))
async def cmd_pause(message: Message, command: CommandObject,
                    cfg: Config, storage: Storage) -> None:
    if not await is_owner(message.from_user.id, storage, cfg):
        return
    chat_id = await _resolve_chat(command.args, storage)
    chat = await _find_chat(storage, chat_id) if chat_id else None
    if chat is None:
        await message.answer("Чат не найден.")
        return
    await storage.set_chat_state(chat["conn_id"], chat_id, "paused")
    await message.answer(
        f"⏸ Чат <code>{chat_id}</code> на паузе — сообщения будут форвардиться тебе."
    )


@router.message(Command("resume"))
async def cmd_resume(message: Message, command: CommandObject,
                     cfg: Config, storage: Storage) -> None:
    if not await is_owner(message.from_user.id, storage, cfg):
        return
    chat_id = await _resolve_chat(command.args, storage)
    chat = await _find_chat(storage, chat_id) if chat_id else None
    if chat is None:
        await message.answer("Чат не найден.")
        return
    await storage.set_chat_state(chat["conn_id"], chat_id, "active")
    await message.answer(f"▶️ Чат <code>{chat_id}</code> возобновлён.")


@router.message(Command("mode"))
async def cmd_mode(message: Message, command: CommandObject,
                   cfg: Config, storage: Storage) -> None:
    if not await is_owner(message.from_user.id, storage, cfg):
        return
    arg = (command.args or "").strip().lower()
    if arg not in ("auto", "manual"):
        cur = await get_mode(cfg, storage)
        await message.answer(f"Текущий режим: <b>{cur}</b>. Использование: /mode auto|manual")
        return
    if arg == "auto" and not cfg.llm_enabled:
        await message.answer("⚠️ auto выбран, но LLM-ключ не задан — фактически будет manual.")
    await storage.set_setting("mode", arg)
    await message.answer(f"Режим переключён: <b>{arg}</b>")


@router.message(Command("forget"))
async def cmd_forget(message: Message, command: CommandObject,
                     cfg: Config, storage: Storage) -> None:
    if not await is_owner(message.from_user.id, storage, cfg):
        return
    chat_id = await _resolve_chat(command.args, storage)
    chat = await _find_chat(storage, chat_id) if chat_id else None
    if chat is None:
        await message.answer("Чат не найден.")
        return
    await storage.clear_history(chat["conn_id"], chat_id)
    await message.answer(f"🧹 История чата <code>{chat_id}</code> очищена.")


# --------------------------------------------------- фидбек (самообучение)

@router.callback_query(lambda c: bool(c.data) and c.data.startswith("fb:"))
async def on_feedback(cq: CallbackQuery, cfg: Config, storage: Storage) -> None:
    """Кнопки под копией авто-ответа: ✅ норм / ❌ нет / ✏️ вариант."""
    if not await is_owner(cq.from_user.id, storage, cfg):
        await cq.answer()
        return
    try:
        _, action, ob_raw = (cq.data or "").split(":")
        ob_id = int(ob_raw)
    except ValueError:
        await cq.answer()
        return

    ob = await storage.get_outbox(ob_id)
    if ob is None:
        await cq.answer("Того ответа уже нет в архиве")
        return
    if ob["verdict"] in ("ok", "no", "variant"):
        await cq.answer("Уже оценено")
        return

    if action == "ok":
        await storage.set_outbox_verdict(ob_id, "ok")
        await storage.add_feedback("ok", ob["text"], ob["chat_id"])
        note = "✅ Записал в примеры персоны"
    elif action == "no":
        await storage.set_outbox_verdict(ob_id, "no")
        await storage.add_feedback("no", ob["text"], ob["chat_id"])
        note = "❌ Записал как анти-пример"
    elif action == "var":
        await storage.set_outbox_verdict(ob_id, "var_pending")
        await storage.set_setting("pending_var", str(ob_id))
        note = "✏️ Присылай свой вариант следующим сообщением"
    else:
        await cq.answer()
        return

    await cq.answer(note)
    if cq.message is not None:
        try:
            await cq.message.edit_text(
                (cq.message.text or "") + f"\n\n<i>{note}</i>",
                reply_markup=None,
            )
        except Exception:  # noqa: BLE001
            pass


@router.callback_query(lambda c: bool(c.data) and c.data.startswith("rv:"))
async def on_review(cq: CallbackQuery, bot: Bot, cfg: Config, storage: Storage) -> None:
    """Решение владельца по ответу, заблокированному guard'ом."""
    if not await is_owner(cq.from_user.id, storage, cfg):
        await cq.answer()
        return
    try:
        _, action, rv_raw = (cq.data or "").split(":")
        rv_id = int(rv_raw)
    except ValueError:
        await cq.answer()
        return

    rv = await storage.get_review(rv_id)
    if rv is None:
        await cq.answer("Того черновика уже нет")
        return
    if rv["verdict"]:
        await cq.answer("Уже решено")
        return

    if action == "send":
        try:
            await bot.send_message(
                chat_id=rv["chat_id"], text=rv["text"],
                business_connection_id=rv["conn_id"],
            )
        except Exception as e:  # noqa: BLE001
            await cq.answer(f"Не отправилось: {str(e)[:120]}")
            log.warning("rv:send не удался: %s", e)
            return
        await storage.add_message(rv["conn_id"], rv["chat_id"], "assistant", rv["text"])
        await storage.set_review_verdict(rv_id, "sent")
        note = "📤 Отправлено в чат"
    elif action == "skip":
        await storage.set_review_verdict(rv_id, "skipped")
        note = "🗑 Пропущен, в чат не ушло"
    else:
        await cq.answer()
        return

    await cq.answer(note)
    if cq.message is not None:
        try:
            await cq.message.edit_text(
                (cq.message.text or "") + f"\n\n<i>{note}</i>",
                reply_markup=None,
            )
        except Exception:  # noqa: BLE001
            pass


@router.message(Command("learn"))
async def cmd_learn(message: Message, cfg: Config, storage: Storage) -> None:
    if not await is_owner(message.from_user.id, storage, cfg):
        return
    counts = await storage.feedback_counts()
    good = counts.get("ok", 0)
    bad = counts.get("no", 0)
    await message.answer(
        "🧠 <b>Самообучение персоны</b>\n"
        f"• Одобрено (примеры стиля): <b>{good}</b>\n"
        f"• Отклонено (анти-примеры): <b>{bad}</b>\n\n"
        "Свежие примеры подмешиваются в промпт модели при каждой генерации "
        "авто-ответа."
    )


# --------------------------------------- текст владельца: вариант / форварды

async def _consume_variant(storage: Storage, ob_id: int, text: str) -> bool:
    ob = await storage.get_outbox(ob_id)
    if ob is None:
        return False
    await storage.set_outbox_verdict(ob["id"], "variant")
    await storage.add_feedback("ok", text, ob["chat_id"])
    await storage.add_feedback("no", ob["text"], ob["chat_id"])
    return True


@router.message(lambda m: bool((m.text or "").strip())
                and not (m.text or "").startswith("/"))
async def owner_text(
    message: Message, bot: Bot, cfg: Config, storage: Storage
) -> None:
    """Текст от владельца: 1) ожидаемый вариант, 2) ответ на копию
    авто-ответа (= вариант), 3) ответ на форвард (ручной режим)."""
    if not message.from_user:
        return
    if not await is_owner(message.from_user.id, storage, cfg):
        return
    text = (message.text or "").strip()

    # 1) ждём вариант после кнопки ✏️
    pend = await storage.get_setting("pending_var")
    if pend:
        await storage.set_setting("pending_var", "")
        if pend.isdigit() and await _consume_variant(storage, int(pend), text):
            await message.answer(
                "✅ Вариант записан: твой — в примеры персоны, "
                "исходный ответ бота — в анти-примеры."
            )
        else:
            await message.answer("Не нашёл тот ответ — вариант пропущен.")
        return

    if message.reply_to_message is None:
        return

    # 2) ответ на копию авто-ответа = вариант от владельца
    ob = await storage.get_outbox_by_owner_msg(message.reply_to_message.message_id)
    if ob is not None:
        await _consume_variant(storage, ob["id"], text)
        await message.answer(
            "✅ Твой вариант — в примеры персоны, ответ бота — в анти-примеры."
        )
        return

    # 3) ответ на форвард (ручной режим)
    conn_id = None
    chat_id = None
    for conn in await storage.all_connections():
        fwd = await storage.get_forward(
            conn["conn_id"], message.reply_to_message.message_id
        )
        if fwd:
            conn_id = conn["conn_id"]
            chat_id = fwd["chat_id"]
            break
    if conn_id is None:
        await message.answer("Это не форвард из чата — не знаю, кому отвечать.")
        return

    await bot.send_message(chat_id=chat_id, text=text, business_connection_id=conn_id)
    await storage.add_message(conn_id, chat_id, "assistant", text)
    # ручной ответ владельца — всегда удачный пример, учим без вопросов
    await storage.add_feedback("ok", text, chat_id)
    await message.answer(f"✅ Отправлено в чат <code>{chat_id}</code> от имени Дмитрия.")
