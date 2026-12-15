
import asyncio
import threading
import os
import re
from flask import Flask
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

app = Flask('bot')


@app.route('/')
def health():
    return "OK", 200


def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host='0.0.0.0', port=port)


TOKEN = os.environ.get("9260971850:AAEAPDn1bhScTV-pvfU2ByiwltQ_imRngc0", "")print(f"DEBUG_TOKEN len={len(TOKEN)} first={TOKEN[:6]!r} last={TOKEN[-4:]!r}")
GITHUB_RAW = "https://raw.githubusercontent.com/Baho7791/uzbekistan-law-bot/main/laws_data/ru/"

FILES = {
    "constitution": ("Конституция", "constitution_ru.txt"),
    "civil_code_part1": ("Гражданский кодекс (часть 1)", "civil_code_ru_part1.txt"),
    "civil_code_part2": ("Гражданский кодекс (часть 2)", "civil_code_ru_part2.txt"),
    "criminal_code": ("Уголовный кодекс", "criminal_code_ru.txt"),
}

bot = Bot(token=TOKEN)
dp = Dispatcher()

ARTICLES_CACHE = {}


def parse_articles(text):
    pattern = re.compile(r'(?:^|\n)\s*Статья\s+(\d+(?:-\d+)?)\s*[\.\-\u2013\u2014]', re.MULTILINE)
    matches = list(pattern.finditer(text))
    articles = {}
    for i, m in enumerate(matches):
        num = m.group(1)
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        articles[num] = text[start:end].strip()
    return articles


async def load_all():
    async with aiohttp.ClientSession() as session:
        for doc_key, (name, filename) in FILES.items():
            url = GITHUB_RAW + filename
            try:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        text = await resp.text()
                        ARTICLES_CACHE[doc_key] = parse_articles(text)
            except Exception:
                pass


def split_long(text, max_len=4000):
    if len(text) <= max_len:
        return [text]
    parts = []
    while len(text) > max_len:
        cut = text.rfind('\n', 0, max_len)
        if cut == -1:
            cut = max_len
        parts.append(text[:cut])
        text = text[cut:].lstrip()
    if text:
        parts.append(text)
    return parts


@dp.message(Command("start"))
async def start(message: types.Message):
    text = "📚 Доступные документы:\n\n"
    for name, _ in FILES.values():
        text += f"• {name}\n"
    text += "\nВведите номер статьи (например, 15)."
    await message.answer(text)


@dp.message()
async def search(message: types.Message):
    query = message.text.strip()
    if not query.isdigit():
        await message.answer("Пожалуйста, введите номер статьи цифрами.")
        return

    if not ARTICLES_CACHE:
        await message.answer("⏳ Загружаю законы, подождите 10–20 секунд...")
        await load_all()
        if not ARTICLES_CACHE:
            await message.answer("❌ Не удалось загрузить файлы. Проверьте путь GITHUB_RAW.")
            return

    found_any = False
    for doc_key, (doc_name, _) in FILES.items():
        articles = ARTICLES_CACHE.get(doc_key, {})
        if query in articles:
            found_any = True
            full = f"📖 {doc_name}, статья {query}:\n\n{articles[query]}"
            for part in split_long(full):
                await message.answer(part)
            await asyncio.sleep(0.3)

    if not found_any:
        await message.answer(f"❌ Статья {query} не найдена ни в одном из документов.")


async def main():
    await load_all()
    await dp.start_polling(bot)


def run_bot():
    asyncio.run(main())


threading.Thread(target=run_flask, daemon=True).start()
run_bot()
