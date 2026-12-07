"""Описание произвольного сообщения для LLM и форвардов."""
from aiogram.types import Message, User


def sender_label(sender: User | None) -> str:
    if not sender:
        return "неизвестный"
    if sender.username:
        return f"{sender.full_name} (@{sender.username})"
    return sender.full_name


def forward_origin_label(m: Message) -> str | None:
    """От кого пересылка.

    Bot API (с 7.0) отдаёт message.forward_origin вместо forward_from/
    forward_sender_name. Для скрытых отправителей приходит тип
    hidden_user с отображаемым именем — т.е. факт пересылки и имя
    видны даже при скрытом отправителе.
    """
    fo = getattr(m, "forward_origin", None)
    if fo is None:
        return None
    t = getattr(fo, "type", "")
    if t == "user":
        u = getattr(fo, "sender_user", None)
        return sender_label(u) if u else "пользователь"
    if t == "hidden_user":
        return getattr(fo, "sender_user_name", None) or "скрытый отправитель"
    if t == "chat":
        c = getattr(fo, "sender_chat", None)
        return getattr(c, "title", None) or "чат"
    if t == "channel":
        c = getattr(fo, "chat", None)
        author = getattr(fo, "author", None)
        title = getattr(c, "title", None) or "канал"
        return f"{title}" + (f", автор {author}" if author else "")
    return "пересылка"


def describe_message(m: Message) -> str:
    body: str | None = m.text

    label = None
    if m.photo:
        label = "🖼 фото"
    elif m.video_note:
        label = "🎥 видеокружок"
    elif m.video:
        label = "🎥 видео"
    elif m.voice or m.audio:
        label = "🎤 голосовое сообщение"
    elif m.sticker:
        label = "⭐ стикер"
    elif m.animation:
        label = "🎞 гифка"
    elif m.document:
        label = f"📄 документ: {m.document.file_name or 'без имени'}"
    elif m.contact:
        label = f"👤 контакт: {m.contact.phone_number}"
    elif m.poll:
        label = f"📊 опрос: {m.poll.question}"
    elif m.location or m.venue:
        label = "📍 геолокация"
    elif m.dice:
        label = f"🎲dice {m.dice.value}"

    parts = []
    if label:
        parts.append(label)
    if m.caption:
        parts.append(m.caption)
    if body is None:
        body = "\n".join(parts) if parts else "[сообщение]"

    fo_label = forward_origin_label(m)
    if fo_label:
        return f"↪️ [переслано от: {fo_label}]\n{body}"
    return body

