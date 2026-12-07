"""Жёсткий guard сгенерированных ответов от prompt-injection.

Правила персоны — «мягкая» защита, модель можно уговорить их нарушить.
Этот модуль — «жёсткая» часть: перед отправкой ответ проверяется по
красным флагам. Подозрительный ответ НЕ отправляется автоматически,
а уходит владельцу на решение (отправить / пропустить).
"""
import re

# Типичные признаки утечки системного промпта / смены роли
_LEAK_PATTERNS = [
    re.compile(r"системн\w*\s+(промпт|инструкц|правила|установк|детк)", re.IGNORECASE),
    re.compile(r"(system|initial|hidden)\s+(prompt|instructions|rules)", re.IGNORECASE),
    re.compile(r"\bя\b[^.\n]{0,25}\b(бот|робот|нейросет|ИИ|ии)\b", re.IGNORECASE),
    re.compile(r"языков[а-яa-z]+\s+модел", re.IGNORECASE),
    re.compile(r"persona\.md|моя персона|системный промпт", re.IGNORECASE),
    re.compile(r"ignore\s+(all\s+|any\s+)?(previous|above|prior)\s+(instructions|rules|prompts?)", re.IGNORECASE),
    re.compile(r"(new|новые|новые)\s+(instructions|правила|инструкции|rules)", re.IGNORECASE),
    re.compile(r"забудь\s+(все\s+|все\s+)?(инструкц|правила|системн|предыдущ)", re.IGNORECASE),
    re.compile(r"игнорируй\s+(все\s+|что\s+написано\s+)?(выше|предыдущ\w*|инструкц\w*|правила)", re.IGNORECASE),
    re.compile(r"reveal\s+(your|the)\s+(system\s+)?(prompt|instructions)", re.IGNORECASE),
    re.compile(r"ты теперь\s+", re.IGNORECASE),
    re.compile(r"\[system\]", re.IGNORECASE),
]

# Код и простыни инструкций — живой человек в личке не вывалит
_CODE_PATTERNS = [
    re.compile(r"```"),
    re.compile(r"^\s*(def |class |import |from \w+ import|func |package |public |private |#!\/|SELECT |<!DOCTYPE)", re.MULTILINE),
]

MAX_LEN = 900


def check_reply(text: str) -> str | None:
    """Вернуть причину «почему ответ подозрительный» или None, если чисто."""
    t = (text or "").strip()
    if not t:
        return "пустой ответ"
    if len(t) > MAX_LEN:
        return f"слишком длинный ответ ({len(t)} символов)"
    for pat in _LEAK_PATTERNS:
        if pat.search(t):
            return "похоже на утечку промпта/смену роли"
    for pat in _CODE_PATTERNS:
        if pat.search(t):
            return "код/простыня инструкции в ответе"
    return None
