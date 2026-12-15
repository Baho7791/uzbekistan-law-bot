import asyncio
import threading
import os
from flask import Flask

app = Flask(__name__)

@app.route('/')
def health():
    return "OK", 200

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host='0.0.0.0', port=port)

# Ваш код бота (импорты и логика)
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

TOKEN = "9260971850:AAEP9eotx3hkEjFi-CiX6irPpovTZTi2wOI"
GITHUB_RAW = "https://raw.githubusercontent.com/Baho7791/uzbekistan-law-bot/main/laws_data/ru/"

bot = Bot(token=TOKEN)
dp = Dispatcher()

DOCUMENTS = {
    "constitution": "Конституция",
    "civil_code_part1": "Гражданский кодекс (часть 1)",
    "civil_code_part2": "Гражданский кодекс (часть 2)",
    "criminal_code": "Уголовный кодекс",
}

@dp.message(Command("start"))
async def start(message: types.Message):
    text = "📚 *Доступные документы:*\n\n"
    for name in DOCUMENTS.values():
        text += f"• {name}\n"
    text += "\nВведите номер статьи (например, 15)."
    await message.answer(text, parse_mode="Markdown")

@dp.message()
async def search(message: types.Message):
    query = message.text.strip()
    if not query.isdigit():
        await message.answer("Пожалуйста, введите номер статьи цифрами.")
        return

    await message.answer("🔍 Ищу...")
    async with aiohttp.ClientSession() as session:
        async with session.get(GITHUB_RAW + "constitution_ru.txt") as resp:
            if resp.status == 200:
                await message.answer(
                    f"Статья {query}: файлы доступны ✅\n"
                    f"Полноценный поиск добавим на следующем шаге."
                )
            else:
                await message.answer("❌ Не удалось загрузить файлы. Проверьте путь GITHUB_RAW.")

def run_bot():
    asyncio.run(dp.start_polling(bot))

# Запускаем Flask в отдельном потоке и бота в основном
threading.Thread(target=run_flask, daemon=True).start()
run_bot()
