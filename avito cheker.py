import requests
import time
import telebot
from datetime import datetime
from telebot import types

# --- Настройки ---
TELEGRAM_TOKEN = "ТОКЕН_ТГ_БОТА"
ADMIN_ID = 123456789   # ← твой Telegram user_id (узнать через @userinfobot)
CLIENT_ID = "ТВОЙ_CLIENT_ID"
CLIENT_SECRET = "ТВОЙ_CLIENT_SECRET"
ACCOUNT_ID = "ID_АККАУНТА_АВИТО"

bot = telebot.TeleBot(TELEGRAM_TOKEN)

avito_token = None
token_expire_time = 0
errors_log = []
seen_ids = set()
last_message = None

# --- Работа с токеном ---
def get_avito_token():
    global avito_token, token_expire_time
    url = "https://api.avito.ru/token/"
    data = {
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET
    }
    response = requests.post(url, data=data, timeout=10)
    result = response.json()
    avito_token = result["access_token"]
    token_expire_time = time.time() + result["expires_in"] - 60

def get_valid_token():
    global avito_token
    if avito_token is None or time.time() >= token_expire_time:
        get_avito_token()
    return avito_token

# --- Получение сообщений ---
def get_avito_messages():
    try:
        token = get_valid_token()
        url = f"https://api.avito.ru/messenger/v1/accounts/{ACCOUNT_ID}/messages"
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        return response.json().get("messages", [])
    except Exception as e:
        errors_log.append(str(e))
        bot.send_message(ADMIN_ID, f" Ошибка при запросе к Авито:\n`{e}`", parse_mode="Markdown")
        return []

# --- Получение объявлений ---
def get_avito_items():
    try:
        token = get_valid_token()
        url = "https://api.avito.ru/core/v1/items"
        headers = {"Authorization": f"Bearer {token}"}
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        return response.json().get("items", [])
    except Exception as e:
        errors_log.append(str(e))
        bot.send_message(ADMIN_ID, f" Ошибка при запросе объявлений:\n`{e}`", parse_mode="Markdown")
        return []

def parse_stats():
    items = get_avito_items()
    active_items = [i for i in items if i.get("status") == "active"]
    active_count = len(active_items)
    active_sum = sum(int(i["price"]["value"]) for i in active_items if "price" in i)

    sold_items = [i for i in items if i.get("status") == "sold"]
    sold_sum = sum(int(i["price"]["value"]) for i in sold_items if "price" in i)

    return active_count, active_sum, sold_sum

# --- Уведомления ---
def notify_telegram(user, timestamp, text):
    global last_message
    last_message = f" {user}\n {timestamp}\n {text}"
    message = (
        f" *Новое сообщение*\n"
        f" От: *{user}*\n"
        f" Время: `{timestamp}`\n"
        f" Текст:_{text}_"
    )
    bot.send_message(ADMIN_ID, message, parse_mode="Markdown")

# --- Админ-панель ---
@bot.message_handler(func=lambda m: m.text == "Админ панель")
def admin_panel(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.chat.id, " У вас нет доступа к этому боту")
        return

    keyboard = types.InlineKeyboardMarkup()
    keyboard.add(types.InlineKeyboardButton(" Статистика сообщений", callback_data="stats"))
    keyboard.add(types.InlineKeyboardButton(" Ошибки", callback_data="errors"))
    keyboard.add(types.InlineKeyboardButton(" Последнее сообщение", callback_data="last"))
    keyboard.add(types.InlineKeyboardButton(" Объявления", callback_data="ads_stats"))
    bot.send_message(message.chat.id, "Выберите действие:", reply_markup=keyboard)

@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, " Нет доступа")
        return

    if call.data == "stats":
        bot.send_message(call.message.chat.id, f" Всего сообщений: {len(seen_ids)}")

    elif call.data == "errors":
        if errors_log:
            bot.send_message(call.message.chat.id, " Последние ошибки:\n" + "\n".join(errors_log[-5:]))
        else:
            bot.send_message(call.message.chat.id, " Ошибок нет")

    elif call.data == "last":
        if last_message:
            bot.send_message(call.message.chat.id, f" Последнее сообщение:\n{last_message}")
        else:
            bot.send_message(call.message.chat.id, "Сообщений пока нет")

    elif call.data == "ads_stats":
        active_count, active_sum, sold_sum = parse_stats()
        bot.send_message(call.message.chat.id,
            f" Статистика объявлений:\n"
            f" Активных: {active_count}\n"
            f" На сумму: {active_sum} ₽\n"
            f" Продано на сумму: {sold_sum} ₽"
        )

# --- Основной цикл ---
def main():
    while True:
        messages = get_avito_messages()
        for msg in messages:
            msg_id = msg["id"]
            if msg_id not in seen_ids:
                user = msg["author"]["name"]
                timestamp = datetime.fromisoformat(msg["created"]).strftime("%d.%m.%Y %H:%M")
                text = msg["content"]["text"]
                notify_telegram(user, timestamp, text)
                seen_ids.add(msg_id)
        time.sleep(30)

if __name__ == "__main__":
    get_avito_token()
    import threading
    threading.Thread(target=main, daemon=True).start()
    bot.polling(none_stop=True)