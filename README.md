# klodmit-ai-bot 🤖

Telegram-бот, который **отвечает в личных чатах Дмитрия Клочихина от его имени**.

Построен на механизме **Connected Business Bots** (Telegram → Автоматизация чатов):
владелец подключает бота в настройках профиля, бот получает `business_message`
апдейты из выбранных чатов и отправляет ответы через
`sendMessage(business_connection_id=...)` — собеседник видит сообщение
как отправленное самим Дмитрием.

## Возможности

- **auto-режим** — LLM-мозг (любой OpenAI-совместимый API) генерирует ответ
  от первого лица с учётом истории чата и персоны (`persona.md`)
- **manual-режим** — бот форвардит входящие владельцу; владелец отвечает
  на форвард — сообщение уходит собеседнику от имени Дмитрия
- **самообучение персоны** — копия каждого авто-ответа приходит владельцу
  с кнопками ✅ норм / ❌ нет / ✏️ вариант: одобренное уходит в промпт как
  примеры стиля, отклонённое — в анти-примеры, вариант владельца считается
  эталоном (исходный ответ бота — анти-примером). Ручные ответы владельца
  учитываются автоматически. Статистика — `/learn`
- **защита от prompt injection** — сообщения собеседника оборачиваются в
  маркеры «недоверенного текста»; сгенерированный ответ проверяется guard'ом
  (утечка промпта, смена роли, код/простыни, длина) — подозрительное не
  уходит автоматически, а приходит владельцу с кнопками «отправить /
  пропустить»
- **один ответ на пучок** — если новое сообщение пришло, пока модель ещё
  генерит ответ этому чату, генерация отменяется и все сообщения объединяются
  в один пучок (без параллельных генераций и 429)
- пер-чатовые паузы (`/pause` / `/resume`), глобальный режим (`/mode`)
- история диалогов (SQLite), синхронизация удалённых сообщений
- typing-индикатор пока думает мозг
- восстановление подключений после рестарта

## Запуск

### Требования
- Python 3.11+ (или Docker)
- Токен бота от @BotFather
- **В BotFather включён Business Mode**: BotFather → бот → Bot Settings → Business Mode → Turn on
- (опционально) ключ OpenAI-совместимого API для auto-режима

### Локально
```bash
python -m venv .venv
.venv/Scripts/activate        # Windows (или source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env        # и заполнить BOT_TOKEN
python -m bot.main
```

### Docker
```bash
cp .env.example .env && nano .env
docker compose up -d --build
```

### Деплой на сервер
```bash
./deploy.sh   # rsync + docker compose up -d --build
```

## Подключение бота (один раз)

1. Telegram → **Настройки** → **Автоматизация чатов** (Chat Automation)
2. Добавить бота → выбрать, в каких чатах ему можно отвечать
   (все / только новые / контакты / без контактов)
3. Готово — бот получит `business_connection` и ответит «✅ Подключён»

## Команды бота (в чате с ботом)

| Команда | Что делает |
|---|---|
| `/start` | помощь |
| `/status` | режим, LLM, счётчики |
| `/chats` | список чатов с id и состоянием |
| `/pause <id>` / `/resume <id>` | пауза чата (форвардить владельцу) |
| `/mode auto\|manual` | глобальный режим |
| `/forget [id]` | очистить историю чата |
| `/learn` | статистика самообучения персоны |

## Архитектура

```
bot/
├── main.py            # точка входа, polling
├── config.py          # env-конфиг
├── storage.py         # SQLite: connections/chats/history/settings/forwards
├── utils.py           # описание медиа-сообщений
├── brain/
│   └── llm.py         # OpenAI chat/completions + персона
└── handlers/
    ├── business.py    # business_connection / business_message / edited / deleted
    └── owner.py       # команды + ручной режим (ответ на форвард)
persona.md             # системный промпт: кто такой Дмитрий и как он пишет
```

### Поток сообщения
```
собеседник → чат Дмитрия
  → business_message (chat_id = чат с собеседником)
  → storage: ensure_chat + история
  → mode?
      auto   → LLMBrain.reply(persona + история + контекст)
               → sendMessage(chat_id, business_connection_id) [typing]
      manual → форвард владельцу + маппинг (conn_id, chat_id)
               → владелец отвечает на форвард
               → sendMessage(chat_id, business_connection_id)
```

## Переменные окружения

См. `.env.example`. Минимум — `BOT_TOKEN`.

## Ссылки

- [Connected business bots — Bot API](https://core.telegram.org/bots/api#businessconnection)
- [Connected business bots — MTProto](https://core.telegram.org/api/bots/connected-business-bots)
- [Анонс фичи (май 2026)](https://telegram.org/blog/ai-bot-revolution-11-new-features)
