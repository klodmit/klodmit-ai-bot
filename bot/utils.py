"""Описание произвольного сообщения для LLM и форвардов."""
from aiogram.types import Message, User


def sender_label(sender: User | None) -> str:
    if not sender:
        return "неизвестный"
    if sender.username:
        return f"{sender.full_name} (@{sender.username})"
    return sender.full_name


def describe_message(m: Message) -> str:
    if m.text:
        return m.text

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
    return "\n".join(parts) if parts else "[сообщение]"
