import os
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import Update, ChatMemberUpdated
from telegram.ext import Application, ChatMemberHandler, ContextTypes

# ---------- Настройка логирования ----------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ---------- Переменные окружения ----------
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_CHAT_ID_STR = os.getenv("ADMIN_CHAT_ID")
CHANNEL_ID_STR = os.getenv("CHANNEL_ID")
TIME_ZONE = os.getenv("TIME_ZONE", "UTC")
TELEGRAM_API_URL = os.getenv("TELEGRAM_API_URL", "https://api.telegram.org/bot")

ADMIN_CHAT_ID = int(ADMIN_CHAT_ID_STR) if ADMIN_CHAT_ID_STR else None
CHANNEL_ID = int(CHANNEL_ID_STR) if CHANNEL_ID_STR else None

# ---------- Преобразование статусов (по Telegram Bot API) ----------
def status_to_ru(status: str) -> str:
    """Преобразует англоязычный статус Telegram в русское название."""
    statuses = {
        "creator": "Владелец",
        "administrator": "Администратор",
        "member": "Участник",
        "restricted": "Ограничен",
        "left": "Не участник",
        "kicked": "Заблокирован",
    }
    return statuses.get(status, status)

# ---------- Вспомогательные функции ----------
def format_datetime(dt: datetime, tz: str) -> str:
    """Приводит время к заданному часовому поясу и форматирует."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo("UTC"))
    return dt.astimezone(ZoneInfo(tz)).strftime("%d.%m.%Y %H:%M:%S")

def get_user_info(user) -> str:
    """Формирует строку с именем, username и ID пользователя."""
    parts = []
    name = " ".join(filter(None, [user.first_name, user.last_name]))
    if name:
        parts.append(name)
    if user.username:
        parts.append(f"@{user.username}")
    parts.append(f"🆔 <code>{user.id}</code>")
    return "\n".join(parts)

async def send_admin_message(app: Application, text: str):
    """Отправляет сообщение администратору."""
    await app.bot.send_message(
        chat_id=ADMIN_CHAT_ID,
        text=text,
        parse_mode="HTML"
    )

# ---------- Обработчики ----------
async def on_startup(app: Application):
    """Вызывается при инициализации приложения."""
    now = datetime.now(ZoneInfo(TIME_ZONE))
    text = (
        "🟢 <b>WATCHFORGE ЗАПУЩЕН</b>\n\n"
        "🤖 Бот успешно запущен и готов к работе.\n"
        f"🕐 Время запуска: {format_datetime(now, TIME_ZONE)}\n"
        f"📡 Канал: <code>{CHANNEL_ID}</code>"
    )
    await send_admin_message(app, text)
    logger.info("Сообщение о запуске отправлено администратору")

async def on_chat_member_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обрабатывает изменения статуса участников канала."""
    chat_member_updated: ChatMemberUpdated = update.chat_member
    if chat_member_updated is None or chat_member_updated.chat.id != CHANNEL_ID:
        return

    old_status = chat_member_updated.old_chat_member.status
    new_status = chat_member_updated.new_chat_member.status
    user = chat_member_updated.new_chat_member.user

    # Статусы, означающие "является участником" (в любом качестве)
    enter_statuses = ["member", "administrator", "restricted", "creator"]

    # Определяем тип события
    if old_status in ["left", "kicked"] and new_status in enter_statuses:
        event_type = "enter"
    elif old_status in enter_statuses and new_status == "left":
        event_type = "left"
    elif new_status == "kicked":
        event_type = "kicked"
    else:
        # Игнорируем другие изменения (например, смена прав)
        return

    # Формируем сообщение
    now = datetime.now(ZoneInfo(TIME_ZONE))
    user_info = get_user_info(user)
    is_bot = "да" if user.is_bot else "нет"
    language = user.language_code or "не указан"
    is_premium = "да" if getattr(user, "is_premium", False) else "нет"

    old_status_ru = status_to_ru(old_status)
    new_status_ru = status_to_ru(new_status)

    if event_type == "enter":
        header = "🟢 <b>ВОШЁЛ В КАНАЛ</b>"
    elif event_type == "left":
        header = "🔴 <b>ВЫШЕЛ ИЗ КАНАЛА</b>"
    elif event_type == "kicked":
        header = "🔴 <b>УДАЛЁН / ЗАБЛОКИРОВАН</b>"
    else:
        return

    lines = [
        header,
        "",
        f"👤 <b>{user_info}</b>",
        f"🕐 {format_datetime(now, TIME_ZONE)}",
        "",
        "ℹ️ <b>ПОЛЬЗОВАТЕЛЬ</b>",
        f"Бот: {is_bot}",
        f"Язык: <code>{language}</code>",
        f"Premium: {is_premium}",
        "",
        "📋 <b>СТАТУС</b>",
        f"Был: {old_status_ru}",
        f"Стал: {new_status_ru}",
    ]

    # Информация о пригласительной ссылке
    invite_link = chat_member_updated.invite_link
    if invite_link:
        invite_name = invite_link.name or "—"
        invite_url = invite_link.invite_link
        lines.extend([
            "",
            "🔗 <b>INVITE</b>",
            f"Название: <code>{invite_name}</code>",
            f"Ссылка: {invite_url}",
        ])

    # Информация об инициаторе изменения
    initiator = chat_member_updated.from_user
    if initiator:
        initiator_name = " ".join(filter(None, [initiator.first_name, initiator.last_name]))
        initiator_username = f" @{initiator.username}" if initiator.username else ""
        lines.extend([
            "",
            "👮 <b>ИНИЦИАТОР</b>",
            f"{initiator_name}{initiator_username}",
            f"ID: <code>{initiator.id}</code>",
        ])

    text = "\n".join(lines)
    await send_admin_message(context.application, text)
    logger.info(f"Отправлено уведомление о событии {event_type} для пользователя {user.id}")

# ---------- Точка входа ----------
def main():
    if not BOT_TOKEN or not ADMIN_CHAT_ID or not CHANNEL_ID:
        logger.error("Не заданы обязательные переменные окружения: BOT_TOKEN, ADMIN_CHAT_ID, CHANNEL_ID")
        return

    # Создаём приложение
    builder = Application.builder().token(BOT_TOKEN)
    if TELEGRAM_API_URL != "https://api.telegram.org/bot":
        builder.base_url(TELEGRAM_API_URL)
    application = builder.build()

    # Регистрируем обработчик chat_member
    application.add_handler(
        ChatMemberHandler(on_chat_member_update, ChatMemberHandler.CHAT_MEMBER)
    )

    # Назначаем функцию, вызываемую при старте
    application.post_init = on_startup

    # Запускаем поллинг
    logger.info("Бот запускается...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
