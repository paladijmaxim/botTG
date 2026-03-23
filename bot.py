import sqlite3
import logging
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ConversationHandler,
    ContextTypes,
)

# ========== Настройки ==========
TOKEN = "8585729349:AAEvpPTjZ6ccEY0x5-QhvE2HqITvkoJGO0g"
ADMIN_ID = 1344524892  # Ваш Telegram ID для уведомлений

# Состояния ConversationHandler
DATE_SELECTION, TIME_SELECTION, CONFIRMATION = range(3)

# Логирование
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)

# ========== Работа с БД ==========
def init_db():
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

def add_appointment(user_id, username, date, time):
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    c.execute(
        "INSERT INTO appointments (user_id, username, date, time, created_at) VALUES (?, ?, ?, ?, ?)",
        (user_id, username, date, time, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def get_appointments(user_id):
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    c.execute("SELECT date, time FROM appointments WHERE user_id = ? ORDER BY date, time", (user_id,))
    rows = c.fetchall()
    conn.close()
    return rows

def get_all_appointments():
    """Получить все записи всех пользователей"""
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    c.execute("SELECT user_id, username, date, time, created_at FROM appointments ORDER BY date, time")
    rows = c.fetchall()
    conn.close()
    return rows

def cancel_appointment(user_id, date, time):
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    c.execute("DELETE FROM appointments WHERE user_id = ? AND date = ? AND time = ?", (user_id, date, time))
    conn.commit()
    conn.close()

def is_slot_free(date, time):
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM appointments WHERE date = ? AND time = ?", (date, time))
    count = c.fetchone()[0]
    conn.close()
    return count == 0

def clear_all_appointments_db():
    """Очистить все записи"""
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    c.execute("DELETE FROM appointments")
    conn.commit()
    conn.close()

def get_stats():
    """Получить статистику"""
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    
    c.execute("SELECT COUNT(*) FROM appointments")
    total = c.fetchone()[0]
    
    c.execute("SELECT COUNT(DISTINCT user_id) FROM appointments")
    unique_users = c.fetchone()[0]
    
    conn.close()
    return total, unique_users

# ========== Генерация слотов ==========
TIME_SLOTS = [
    "18:00", "19:00", "20:00", "21:00", "22:00", "23:00", "00:00", "01:00", "02:00", "03:00"
]

def get_available_slots(date):
    available = []
    for time_slot in TIME_SLOTS:
        if is_slot_free(date, time_slot):
            available.append(time_slot)
    return available

def get_next_days(days=5):
    today = datetime.now().date()
    dates = []
    for i in range(days):
        date_obj = today + timedelta(days=i)
        dates.append(date_obj.strftime("%Y-%m-%d"))
    return dates

# ========== Команды ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🌟 *Добро пожаловать в самый важный бот! (потому что сделан Максимкой)*\n\n"
        "Я помогу Вам записаться на встречу с Pd.\n"
        "Используйте кнопки ниже, чтобы выбрать дату и время.\n\n"
        "Доступные команды:\n"
        "/book — записаться на сессию\n"
        "/my — мои записи\n"
        "/cancel — отменить запись\n",
        parse_mode="Markdown"
    )

async def book_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    dates = get_next_days()
    keyboard = []
    for date in dates:
        date_obj = datetime.strptime(date, "%Y-%m-%d")
        display = date_obj.strftime("%d.%m.%Y")
        keyboard.append([InlineKeyboardButton(display, callback_data=f"date_{date}")])
    keyboard.append([InlineKeyboardButton("Отмена", callback_data="cancel")])
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text("📅 *Выберите дату:*", parse_mode="Markdown", reply_markup=reply_markup)
    return DATE_SELECTION

async def date_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "cancel":
        await query.edit_message_text("Запись отменена.")
        return ConversationHandler.END

    if data.startswith("date_"):
        date = data.split("_")[1]
        context.user_data["booking_date"] = date

        available_slots = get_available_slots(date)
        if not available_slots:
            await query.edit_message_text(
                f"😔 На {date} нет свободных слотов. Попробуйте другую дату.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Назад", callback_data="back_to_dates")]])
            )
            return DATE_SELECTION

        keyboard = []
        for slot in available_slots:
            keyboard.append([InlineKeyboardButton(slot, callback_data=f"time_{slot}")])
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="back_to_dates")])
        reply_markup = InlineKeyboardMarkup(keyboard)

        date_obj = datetime.strptime(date, "%Y-%m-%d")
        await query.edit_message_text(
            f"🕒 *Выберите время на {date_obj.strftime('%d.%m.%Y')}:*",
            parse_mode="Markdown",
            reply_markup=reply_markup
        )
        return TIME_SELECTION

async def back_to_dates(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    dates = get_next_days()
    keyboard = []
    for date in dates:
        date_obj = datetime.strptime(date, "%Y-%m-%d")
        display = date_obj.strftime("%d.%m.%Y")
        keyboard.append([InlineKeyboardButton(display, callback_data=f"date_{date}")])
    keyboard.append([InlineKeyboardButton("Отмена", callback_data="cancel")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text("📅 *Выберите дату:*", parse_mode="Markdown", reply_markup=reply_markup)
    return DATE_SELECTION

async def time_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "back_to_dates":
        return await back_to_dates(update, context)

    if data.startswith("time_"):
        time_slot = data.split("_")[1]
        date = context.user_data["booking_date"]

        if not is_slot_free(date, time_slot):
            await query.edit_message_text("⚠️ К сожалению, этот слот уже занят. Попробуйте другой.")
            return await back_to_dates(update, context)

        context.user_data["booking_time"] = time_slot

        date_obj = datetime.strptime(date, "%Y-%m-%d")
        keyboard = [
            [InlineKeyboardButton("Подтвердить", callback_data="confirm_yes")],
            [InlineKeyboardButton("Выбрать заново", callback_data="restart")],
            [InlineKeyboardButton("Отмена", callback_data="cancel")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            f"📝 *Подтверждение записи*\n\n"
            f"📅 Дата: {date_obj.strftime('%d.%m.%Y')}\n"
            f"🕒 Время: {time_slot}\n\n"
            f"Всё верно?",
            parse_mode="Markdown",
            reply_markup=reply_markup
        )
        return CONFIRMATION

async def confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "cancel":
        await query.edit_message_text("Запись отменена.")
        return ConversationHandler.END

    if data == "restart":
        return await back_to_dates(update, context)

    if data == "confirm_yes":
        user_id = update.effective_user.id
        username = update.effective_user.username or ""
        date = context.user_data["booking_date"]
        time_slot = context.user_data["booking_time"]

        if not is_slot_free(date, time_slot):
            await query.edit_message_text("⚠️ Извините, этот слот уже занят. Попробуйте записаться на другое время.")
            return ConversationHandler.END

        add_appointment(user_id, username, date, time_slot)

        date_obj = datetime.strptime(date, "%Y-%m-%d")
        await query.edit_message_text(
            f"*Вы успешно записаны!*\n\n"
            f"📅 {date_obj.strftime('%d.%m.%Y')} в {time_slot}\n\n"
            f"Максим-Артем будет ждать встречи, Павел Владимирович! ✨\n\n"
            f"Если нужно отменить запись, используйте /cancel",
            parse_mode="Markdown"
        )

        if ADMIN_ID:
            await context.bot.send_message(
                ADMIN_ID,
                f"🔔 *Новая запись!*\n\n"
                f"👤 Пользователь: @{username} (ID: {user_id})\n"
                f"📅 Дата: {date_obj.strftime('%d.%m.%Y')}\n"
                f"🕒 Время: {time_slot}",
                parse_mode="Markdown"
            )
        return ConversationHandler.END

async def my_appointments(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    appointments = get_appointments(user_id)
    if not appointments:
        await update.message.reply_text("📭 У вас нет активных записей.")
        return

    text = "📋 *Ваши записи:*\n\n"
    for date, time_slot in appointments:
        date_obj = datetime.strptime(date, "%Y-%m-%d")
        text += f"📅 {date_obj.strftime('%d.%m.%Y')} в {time_slot}\n"
    await update.message.reply_text(text, parse_mode="Markdown")

async def cancel_booking(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    appointments = get_appointments(user_id)
    if not appointments:
        await update.message.reply_text("У вас нет активных записей для отмены.")
        return

    keyboard = []
    for date, time_slot in appointments:
        date_obj = datetime.strptime(date, "%Y-%m-%d")
        display = f"{date_obj.strftime('%d.%m.%Y')} {time_slot}"
        keyboard.append([InlineKeyboardButton(display, callback_data=f"cancel_{date}_{time_slot}")])
    keyboard.append([InlineKeyboardButton("Отмена", callback_data="cancel_operation")])
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text("Выберите запись для отмены:", reply_markup=reply_markup)

async def cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "cancel_operation":
        await query.edit_message_text("Отмена записи не выполнена.")
        return

    if data.startswith("cancel_"):
        _, date, time_slot = data.split("_", 2)
        user_id = update.effective_user.id
        cancel_appointment(user_id, date, time_slot)
        await query.edit_message_text(f"Запись на {date} в {time_slot} отменена.")

async def cancel_conversation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Операция отменена.")
    return ConversationHandler.END

# ========== АДМИН-ФУНКЦИИ ==========

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Панель администратора"""
    user_id = update.effective_user.id
    
    if user_id != ADMIN_ID:
        await update.message.reply_text("У вас нет доступа к админ-панели.")
        return
    
    keyboard = [
        [InlineKeyboardButton("Все записи", callback_data="admin_all")],
        [InlineKeyboardButton("Записи на сегодня", callback_data="admin_today")],
        [InlineKeyboardButton("Записи на завтра", callback_data="admin_tomorrow")],
        [InlineKeyboardButton("Очистить все записи", callback_data="admin_clear")],
        [InlineKeyboardButton("Статистика", callback_data="admin_stats")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "🔐 *Админ-панель*\n\nВыберите действие:",
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик админ-кнопок"""
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    if user_id != ADMIN_ID:
        await query.edit_message_text("Доступ запрещен.")
        return
    
    action = query.data
    
    if action == "admin_all":
        await show_all_appointments(query)
    elif action == "admin_today":
        await show_today_appointments(query)
    elif action == "admin_tomorrow":
        await show_tomorrow_appointments(query)
    elif action == "admin_clear":
        await confirm_clear_all(query)
    elif action == "admin_stats":
        await show_stats(query)
    elif action == "admin_confirm_clear":
        await clear_all_appointments(query)
    elif action == "admin_cancel_clear":
        await query.edit_message_text("Очистка отменена.")

async def show_all_appointments(query):
    """Показать все записи"""
    rows = get_all_appointments()
    
    if not rows:
        await query.edit_message_text("📭 Нет ни одной записи.")
        return
    
    text = "*ВСЕ ЗАПИСИ*\n\n"
    for user_id, username, date, time_slot, created_at in rows:
        date_obj = datetime.strptime(date, "%Y-%m-%d")
        text += f"@{username or user_id}\n"
        text += f"{date_obj.strftime('%d.%m.%Y')} в {time_slot}\n"
        text += f"Создано: {created_at[:16]}\n"
        text += "─" * 20 + "\n"
        
        if len(text) > 3500:
            await query.message.reply_text(text, parse_mode="Markdown")
            text = ""
    
    if text:
        await query.edit_message_text(text, parse_mode="Markdown")

async def show_today_appointments(query):
    """Показать записи на сегодня"""
    today = datetime.now().date().strftime("%Y-%m-%d")
    today_display = datetime.now().strftime("%d.%m.%Y")
    
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    c.execute("SELECT user_id, username, time FROM appointments WHERE date = ? ORDER BY time", (today,))
    rows = c.fetchall()
    conn.close()
    
    if not rows:
        await query.edit_message_text(f"📭 На сегодня ({today_display}) нет записей.")
        return
    
    text = f"*ЗАПИСИ НА СЕГОДНЯ ({today_display})*\n\n"
    for user_id, username, time_slot in rows:
        text += f"🕒 {time_slot} — @{username or user_id}\n"
    
    await query.edit_message_text(text, parse_mode="Markdown")

async def show_tomorrow_appointments(query):
    """Показать записи на завтра"""
    tomorrow = (datetime.now().date() + timedelta(days=1)).strftime("%Y-%m-%d")
    tomorrow_display = (datetime.now().date() + timedelta(days=1)).strftime("%d.%m.%Y")
    
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    c.execute("SELECT user_id, username, time FROM appointments WHERE date = ? ORDER BY time", (tomorrow,))
    rows = c.fetchall()
    conn.close()
    
    if not rows:
        await query.edit_message_text(f"📭 На завтра ({tomorrow_display}) нет записей.")
        return
    
    text = f"*ЗАПИСИ НА ЗАВТРА ({tomorrow_display})*\n\n"
    for user_id, username, time_slot in rows:
        text += f"🕒 {time_slot} — @{username or user_id}\n"
    
    await query.edit_message_text(text, parse_mode="Markdown")

async def confirm_clear_all(query):
    """Подтверждение очистки всех записей"""
    keyboard = [
        [InlineKeyboardButton("ДА, УДАЛИТЬ ВСЕ", callback_data="admin_confirm_clear")],
        [InlineKeyboardButton("ОТМЕНА", callback_data="admin_cancel_clear")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        " *ВНИМАНИЕ!*\n\nВы уверены, что хотите удалить ВСЕ записи?\nЭто действие нельзя отменить!",
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def clear_all_appointments(query):
    """Очистить все записи"""
    clear_all_appointments_db()
    await query.edit_message_text("Все записи успешно удалены!")

async def show_stats(query):
    """Показать статистику"""
    total, unique_users = get_stats()
    
    # Получаем записи на ближайшие 7 дней
    conn = sqlite3.connect("appointments.db")
    c = conn.cursor()
    today = datetime.now().date()
    week_stats = []
    for i in range(7):
        date = (today + timedelta(days=i)).strftime("%Y-%m-%d")
        c.execute("SELECT COUNT(*) FROM appointments WHERE date = ?", (date,))
        count = c.fetchone()[0]
        date_obj = datetime.strptime(date, "%Y-%m-%d")
        week_stats.append(f"{date_obj.strftime('%d.%m')}: {count} зап.")
    conn.close()
    
    text = f"📊 *СТАТИСТИКА*\n\n"
    text += f"📝 Всего записей: {total}\n"
    text += f"👥 Уникальных пользователей: {unique_users}\n\n"
    text += f"*Ближайшие 7 дней:*\n"
    text += "\n".join(week_stats)
    
    await query.edit_message_text(text, parse_mode="Markdown")

# ========== Главная функция ==========
def main():
    init_db()

    app = Application.builder().token(TOKEN).build()

    # ConversationHandler для записи
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("book", book_start)],
        states={
            DATE_SELECTION: [CallbackQueryHandler(date_selected, pattern="^(date_|cancel)")],
            TIME_SELECTION: [CallbackQueryHandler(time_selected, pattern="^(time_|back_to_dates|cancel)")],
            CONFIRMATION: [CallbackQueryHandler(confirm, pattern="^(confirm_yes|restart|cancel)")],
        },
        fallbacks=[CommandHandler("cancel", cancel_conversation)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_handler)
    app.add_handler(CommandHandler("my", my_appointments))
    app.add_handler(CommandHandler("cancel", cancel_booking))
    app.add_handler(CallbackQueryHandler(cancel_callback, pattern="^(cancel_)"))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^admin_"))

    print("✅ Бот успешно запущен!")
    print(f"👤 Администратор ID: {ADMIN_ID}")
    print("Найдите бота в Telegram и отправьте /start")
    app.run_polling()

if __name__ == "__main__":
    main()