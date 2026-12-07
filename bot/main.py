"""klodmit-ai-bot — Telegram-бот, отвечающий от имени Дмитрия Клочихина.

Использует Connected Business Bots (Chat Automation):
пользователь подключает бота в Настройках → Автоматизация чатов,
бот получает business_message апдейты и отвечает от имени владельца
через sendMessage(business_connection_id=...).
"""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from .config import Config
from .storage import Storage
from .brain.llm import LLMBrain
from .debounce import Debouncer
from .handlers import business as business_handlers
from .handlers import owner as owner_handlers

log = logging.getLogger("klodmit-bot")


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    cfg = Config.from_env()
    storage = Storage(cfg.db_path)
    await storage.init()

    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    brain = LLMBrain(cfg)

    dp = Dispatcher()
    dp["cfg"] = cfg
    dp["storage"] = storage
    dp["brain"] = brain
    dp["debouncer"] = Debouncer(cfg.debounce_seconds)
    dp.include_router(business_handlers.router)
    dp.include_router(owner_handlers.router)

    await bot.set_my_commands(
        [
            BotCommand(command="start", description="О боте и помощь"),
            BotCommand(command="status", description="Состояние бота"),
            BotCommand(command="chats", description="Список чатов"),
            BotCommand(command="pause", description="Пауза для чата"),
            BotCommand(command="resume", description="Возобновить чат"),
            BotCommand(command="mode", description="Режим: auto / manual"),
            BotCommand(command="forget", description="Очистить историю чата"),
            BotCommand(command="learn", description="Статистика самообучения персоны"),
        ]
    )

    me = await bot.get_me()
    log.info("Bot @%s (id=%s) запущен", me.username, me.id)
    dp["bot_id"] = me.id

    # Подтягиваем актуальные подключения (могли измениться пока бот лежал)
    await business_handlers.refresh_connections(bot, storage)

    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
