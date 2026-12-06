"""Команды владельца и ручной режим (ответ на форвард = ответ собеседнику)."""
import html
import logging

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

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
        "/forget [chat_id] — очистить историю\n\n"
        "В ручном режиме: <b>ответь на форвард</b> — сообщение уйдёт "
        "собеседнику от имени Дмитрия."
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


# --------------------------------------------------- ручной режим (форварды)

@router.message(lambda m: m.reply_to_message is not None
                and not (m.text or "").startswith("/"))
async def owner_reply_to_forward(
    message: Message, bot: Bot, cfg: Config, storage: Storage
) -> None:
    """Владелец ответил на форвард → отправляем текст собеседнику от имени Дмитрия."""
    if not message.from_user:
        return
    if not await is_owner(message.from_user.id, storage, cfg):
        return
    text = (message.text or "").strip()
    if not text:
        return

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
    await message.answer(f"✅ Отправлено в чат <code>{chat_id}</code> от имени Дмитрия.")
