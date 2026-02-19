import os
from threading import Thread
from flask import Flask
from pyrogram import Client, filters

# --- ЧАСТЬ 1: ФАЛЬШИВЫЙ ВЕБ-СЕРВЕР ---
# Нужен, чтобы Render думал, что это сайт, и не выключал его,
# а также чтобы UptimeRobot мог его "пинговать".

app = Flask('')

@app.route('/')
def home():
    return "Bot is running!"

def run_http():
    # Render выдает порт через переменную окружения. Если её нет, используем 8080.
    port = int(os.environ.get("PORT", 8080))
    # 0.0.0.0 означает "слушать весь интернет"
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_http)
    t.start()


# --- ЧАСТЬ 2: НАСТРОЙКИ БОТА ---

# Получаем ключи из "сейфа" Render (переменных окружения)
API_ID = os.environ.get("API_ID")
API_HASH = os.environ.get("API_HASH")
BOT_TOKEN = os.environ.get("BOT_TOKEN")

# Создаем бота
bot = Client(
    "mafia_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN # <--- ГЛАВНОЕ ОТЛИЧИЕ ОТ USERBOT (тут токен)
)

# --- ЧАСТЬ 3: ЛОГИКА БОТА ---

@bot.on_message(filters.command("start"))
def start_command(client, message):
    message.reply("Привет! Я бот для Мафии. Я работаю на сервере!")

# Тут можно писать остальной код для Мафии...


# --- ЧАСТЬ 4: ЗАПУСК ВСЕГО ---
if __name__ == "__main__":
    keep_alive()  # Запускаем веб-сервер в фоновом потоке
    bot.run()     # Запускаем бота в основном потоке
