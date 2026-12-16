import asyncio
import threading
import os
import re
import html as html_lib
from flask import Flask
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo,
)

app = Flask('bot')


@app.route('/')
def health():
    return "OK", 200


def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host='0.0.0.0', port=port)


# === ЗАМЕНИ НА СВОЙ РЕАЛЬНЫЙ ТОКЕН ===
TOKEN = "9260971850:AAEHathq4dxXXBomsI_vmafozg6o2L-TUBs"
# ======================================

GITHUB_RAW = "https://raw.githubusercontent.com/Baho7791/uzbekistan-law-bot/main/laws_data/ru/"
MINI_APP_URL = "https://baho7791.github.io/uzbekistan-law-bot/"

FILES = {
    "constitution": ("Конституция", "constitution_ru.txt"),
    "civil_code_part1": ("Гражданский кодекс (часть 1)", "civil_code_ru_part1.txt"),
    "civil_code_part2": ("Гражданский кодекс (часть 2)", "civil_code_ru_part2.txt"),
    "criminal_code": ("Уголовный кодекс", "criminal_code_ru.txt"),
}

bot = Bot(token=TOKEN)
dp = Dispatcher()

ARTICLES_CACHE = {}
USER_CHOICE = {}


def strip_html(text):
    text = re.sub(r'<(script|style)[^>]*>.*?</\1>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'</?(p|div|br|tr|h[1-6]|li)[^>]*>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<[^>]+>', '', text)
    text = html_lib.unescape(text)
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n\s*\n+', '\n\n', text)
    return text


def parse_articles(text):
    article_pattern = re.compile(r'(?im)^\s*Статья\s+(\d+(?:[\u2013\u2014-]\d+)?)\b')
    boundary_pattern = re.compile(r'(?im)^\s*(?:Глава|Раздел)\s+[IVXLC\d]+\s*[\.\s]')

    article_matches = list(article_pattern.finditer(text))
    boundary_matches = list(boundary_pattern.finditer(text))

    articles = {}
    for i, m in enumerate(article_matches):
        num = m.group(1).replace('\u2013', '-').replace('\u2014', '-')
        start = m.start()
        end = article_matches[i + 1].start() if i + 1 < len(article_matches) else len(text)
        for b in boundary_matches:
            if b.start() > start and b.start() < end:
                end = b.start()
                break
        articles[num] = text[start:end].strip()
    return articles


async def load_all():
    async with aiohttp.ClientSession() as session:
        for doc_key, (name, filename) in FILES.items():
            url = GITHUB_RAW + filename
            try:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        raw = await resp.text()
                        text = strip_html(raw)
                        articles = parse_articles(text)
                        ARTICLES_CACHE[doc_key] = articles
                        print(f"DEBUG {filename}: articles={len(articles)}")
                    else:
                        print(f"DEBUG {filename}: HTTP {resp.status}")
            except Exception as e:
                print(f"DEBUG {filename} ERROR: {e}")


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


def get_reply_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[
            KeyboardButton(text="📚 Меню"),
            KeyboardButton(text="💳 Подписка"),
        ]],
        resize_keyboard=True,
        persistent=True,
    )


def get_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📜 Конституция", callback_data="doc:constitution")],
        [InlineKeyboardButton(text="📕 ГК часть 1", callback_data="doc:civil_code_part1")],
        [InlineKeyboardButton(text="📗 ГК часть 2", callback_data="doc:civil_code_part2")],
        [InlineKeyboardButton(text="📘 Уголовный кодекс", callback_data="doc:criminal_code")],
        [InlineKeyboardButton(text="📚 Все документы", callback_data="doc:all")],
    ])


@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer(
        "📚 *Kodeks Kompas* — справочник по законодательству Узбекистана.\n\n"
        "Используйте кнопки внизу экрана: *📚 Меню* — выбрать документ, *💳 Подписка* — оформить доступ.",
        reply_markup=get_reply_kb(),
        parse_mode="Markdown",
    )
    await message.answer("Выберите документ для поиска:", reply_markup=get_menu_kb())


@dp.message(lambda m: m.text == "📚 Меню")
async def menu_button(message: types.Message):
    await message.answer("Выберите документ для поиска:", reply_markup=get_menu_kb())


@dp.message(lambda m: m.text == "💳 Подписка")
async def subscribe_button(message: types.Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Открыть тарифы", web_app=WebAppInfo(url=MINI_APP_URL))]
    ])
    await message.answer(
        "Оформите подписку на доступ ко всем кодексам:",
        reply_markup=kb,
    )


@dp.callback_query(lambda c: c.data and c.data.startswith("doc:"))
async def on_doc_choice(callback: types.CallbackQuery):
    doc_key = callback.data.split(":", 1)[1]
    USER_CHOICE[callback.from_user.id] = doc_key
    name = "Все документы" if doc_key == "all" else FILES[doc_key][0]
    await callback.message.edit_text(
        f"✅ Выбран документ: *{name}*\n\nВведите номер статьи (например, 15).\n\n"
        f"Сменить: кнопка *📚 Меню* внизу.",
        parse_mode="Markdown",
    )
    await callback.answer()


@dp.message()
async def search(message: types.Message):
    query = message.text.strip()
    if not query.isdigit():
        await message.answer("Введите номер статьи цифрами. Кнопка *📚 Меню* — выбрать документ.")
        return

    if not ARTICLES_CACHE:
        await message.answer("⏳ Загружаю законы, подождите 10–20 секунд...")
        await load_all()
        if not ARTICLES_CACHE:
            await message.answer("❌ Не удалось загрузить файлы.")
            return

    choice = USER_CHOICE.get(message.from_user.id, "all")
    docs_to_search = list(FILES.keys()) if choice == "all" else [choice]

    found_any = False
    for doc_key in docs_to_search:
        doc_name = FILES[doc_key][0]
        articles = ARTICLES_CACHE.get(doc_key, {})
        if query in articles:
            found_any = True
            full = f"📖 {doc_name}, статья {query}:\n\n{articles[query]}"
            for part in split_long(full):
                await message.answer(part)
            await asyncio.sleep(0.3)

    if not found_any:
        await message.answer(f"❌ Статья {query} не найдена. Кнопка *📚 Меню* — сменить документ.")


async def main():
    await load_all()
    await dp.start_polling(bot)


def run_bot():
    asyncio.run(main())


threading.Thread(target=run_flask, daemon=True).start()
run_bot()
