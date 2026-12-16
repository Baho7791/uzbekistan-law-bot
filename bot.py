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

GITHUB_RAW = "https://raw.githubusercontent.com/Baho7791/uzbekistan-law-bot/main/laws_data/"
MINI_APP_URL = "https://baho7791.github.io/uzbekistan-law-bot/"

LANG_NAMES = {
    "ru": "🇷🇺 Русский",
    "uz": "🇺🇿 Oʻzbekcha",
}

LANG_FILES = {
    "ru": {
        "constitution": ("Конституция", "ru/constitution_ru.txt"),
        "civil_code_part1": ("ГК часть 1", "ru/civil_code_ru_part1.txt"),
        "civil_code_part2": ("ГК часть 2", "ru/civil_code_ru_part2.txt"),
        "criminal_code": ("Уголовный кодекс", "ru/criminal_code_ru.txt"),
    },
    "uz": {
        "constitution": ("Konstitutsiya", "uz/constitution_uz.txt"),
        "civil_code_part1": ("FK 1-qism", "uz/civil_code_uz_part1.txt"),
        "civil_code_part2": ("FK 2-qism", "uz/civil_code_uz_part2.txt"),
        "criminal_code": ("Jinoyat kodeksi", "uz/criminal_code_uz.txt"),
    },
}

MAX_ARTICLE = {
    "constitution": 200,
    "civil_code_part1": 400,
    "civil_code_part2": 1300,
    "criminal_code": 300,
}

bot = Bot(token=TOKEN)
dp = Dispatcher()

ARTICLES_CACHE = {"ru": {}, "uz": {}}
USER_LANG = {}
USER_CHOICE = {}


def strip_html(text):
    text = re.sub(r'<(script|style)[^>]*>.*?</\1>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'</?(p|div|br|tr|h[1-6]|li)[^>]*>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<[^>]+>', '', text)
    text = html_lib.unescape(text)
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n\s*\n+', '\n\n', text)
    return text


def parse_articles(text, doc_key):
    max_num = MAX_ARTICLE.get(doc_key, 1000)
    article_pattern = re.compile(
        r'(?im)^\s*(?:Статья\s+(\d{1,4}(?:[\u2013\u2014-]\d{1,3})?)\b|(\d{1,4}(?:[\u2013\u2014-]\d{1,3})?)\s*-\s*(?:modda|модда)\b)'
    )
    boundary_pattern = re.compile(
        r'(?im)^\s*(?:Глава|Раздел|[IVXLC\d]+\s+bob\b|[A-Z\u02bb\u02bc\u2018\u2019]+\s+BO[\u02bb\u02bc\u2018\u2019]LIM\b)'
    )

    article_matches = []
    for m in article_pattern.finditer(text):
        raw = m.group(1) or m.group(2)
        raw = raw.replace('\u2013', '-').replace('\u2014', '-')
        try:
            base = int(raw.split('-')[0])
        except ValueError:
            continue
        if base <= max_num:
            article_matches.append((m, raw))

    boundary_matches = list(boundary_pattern.finditer(text))

    articles = {}
    for i, (m, num) in enumerate(article_matches):
        start = m.start()
        end = article_matches[i + 1][0].start() if i + 1 < len(article_matches) else len(text)
        for b in boundary_matches:
            if b.start() > start and b.start() < end:
                end = b.start()
                break
        articles[num] = text[start:end].strip()
    return articles


def article_stats(articles):
    if not articles:
        return 0, None, None
    base_nums = []
    for key in articles.keys():
        try:
            base_nums.append(int(key.split('-')[0]))
        except (ValueError, IndexError):
            continue
    if not base_nums:
        return len(articles), None, None
    return len(articles), min(base_nums), max(base_nums)


async def load_all():
    async with aiohttp.ClientSession() as session:
        for lang, docs in LANG_FILES.items():
            for doc_key, (name, path) in docs.items():
                url = GITHUB_RAW + path
                try:
                    async with session.get(url) as resp:
                        if resp.status == 200:
                            raw = await resp.text()
                            text = strip_html(raw)
                            articles = parse_articles(text, doc_key)
                            ARTICLES_CACHE[lang][doc_key] = articles
                            cnt, lo, hi = article_stats(articles)
                            print(f"DEBUG {path}: articles={cnt} range={lo}-{hi}", flush=True)
                        else:
                            print(f"DEBUG {path}: HTTP {resp.status}", flush=True)
                except Exception as e:
                    print(f"DEBUG {path} ERROR: {e}", flush=True)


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
        keyboard=[
            [KeyboardButton(text="📚 Меню"), KeyboardButton(text="💳 Подписка")],
            [KeyboardButton(text="🌐 Язык"), KeyboardButton(text="ℹ️ Инфо")],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def doc_label(lang, doc_key):
    name = LANG_FILES[lang][doc_key][0]
    cnt, lo, hi = article_stats(ARTICLES_CACHE[lang].get(doc_key, {}))
    if lo and hi:
        return f"{name} ({lo}–{hi})"
    return f"{name} (—)"


def get_menu_kb(lang):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"📜 {doc_label(lang, 'constitution')}", callback_data="doc:constitution")],
        [InlineKeyboardButton(text=f"📕 {doc_label(lang, 'civil_code_part1')}", callback_data="doc:civil_code_part1")],
        [InlineKeyboardButton(text=f"📗 {doc_label(lang, 'civil_code_part2')}", callback_data="doc:civil_code_part2")],
        [InlineKeyboardButton(text=f"📘 {doc_label(lang, 'criminal_code')}", callback_data="doc:criminal_code")],
        [InlineKeyboardButton(text="📚 Все документы", callback_data="doc:all")],
    ])


def get_lang_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru")],
        [InlineKeyboardButton(text="🇺🇿 Oʻzbekcha", callback_data="lang:uz")],
    ])


def user_lang(uid):
    return USER_LANG.get(uid, "ru")


@dp.message(Command("start"))
async def start(message: types.Message):
    lang = user_lang(message.from_user.id)
    await message.answer(
        "📚 *Kodeks Kompas* — справочник по законодательству Узбекистана.\n\n"
        "Кнопки внизу: *📚 Меню* — выбрать документ, *💳 Подписка* — тарифы, *🌐 Язык* — сменить язык.",
        reply_markup=get_reply_kb(),
        parse_mode="Markdown",
    )
    await message.answer(
        f"Выберите документ ({LANG_NAMES[lang]}).\nВ скобках — диапазон статей:",
        reply_markup=get_menu_kb(lang),
    )


@dp.message(Command("debug"))
async def debug_cmd(message: types.Message):
    lines = ["🔧 Состояние кэша:"]
    for lang in ["ru", "uz"]:
        for doc_key in LANG_FILES[lang]:
            cnt, lo, hi = article_stats(ARTICLES_CACHE[lang].get(doc_key, {}))
            name = LANG_FILES[lang][doc_key][0]
            lines.append(f"• {lang}/{name}: {cnt} (1..{hi if hi else '—'})")
    await message.answer("\n".join(lines))


@dp.message(lambda m: m.text == "📚 Меню")
async def menu_button(message: types.Message):
    lang = user_lang(message.from_user.id)
    await message.answer(
        f"Выберите документ ({LANG_NAMES[lang]}):",
        reply_markup=get_menu_kb(lang),
    )


@dp.message(lambda m: m.text == "🌐 Язык")
async def lang_button(message: types.Message):
    await message.answer("Выберите язык / Tilni tanlang:", reply_markup=get_lang_kb())


@dp.message(lambda m: m.text == "ℹ️ Инфо")
async def info_button(message: types.Message):
    await message.answer(
        "ℹ️ *Kodeks Kompas*\n\n"
        "Бот-справочник по законодательству Узбекистана.\n"
        "Доступны: Конституция, ГК ч.1, ГК ч.2, УК.\n\n"
        "Как пользоваться:\n"
        "1. *📚 Меню* — выбрать документ (в скобках — диапазон статей).\n"
        "2. Введите номер статьи — бот пришлёт текст.\n"
        "3. *🌐 Язык* — сменить язык.\n"
        "4. *💳 Подписка* — оформить доступ.",
        parse_mode="Markdown",
    )


@dp.message(lambda m: m.text == "💳 Подписка")
async def subscribe_button(message: types.Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Открыть тарифы", web_app=WebAppInfo(url=MINI_APP_URL))]
    ])
    await message.answer("Оформите подписку на доступ ко всем кодексам:", reply_markup=kb)


@dp.callback_query(lambda c: c.data and c.data.startswith("lang:"))
async def on_lang_choice(callback: types.CallbackQuery):
    lang = callback.data.split(":", 1)[1]
    USER_LANG[callback.from_user.id] = lang
    USER_CHOICE.pop(callback.from_user.id, None)
    await callback.message.edit_text(
        f"✅ Язык: *{LANG_NAMES[lang]}*\n\nВыберите документ:",
        reply_markup=get_menu_kb(lang),
        parse_mode="Markdown",
    )
    await callback.answer()


@dp.callback_query(lambda c: c.data and c.data.startswith("doc:"))
async def on_doc_choice(callback: types.CallbackQuery):
    doc_key = callback.data.split(":", 1)[1]
    lang = user_lang(callback.from_user.id)
    USER_CHOICE[callback.from_user.id] = doc_key
    docs = LANG_FILES[lang]

    if doc_key == "all":
        total = sum(len(ARTICLES_CACHE[lang].get(k, {})) for k in docs)
        text = (
            "✅ Выбран документ: *Все документы*\n\n"
            f"📊 Всего статей: *{total}*\n\n"
            "Введите номер статьи (например, 15).\n\n"
            "Сменить: кнопка *📚 Меню* внизу."
        )
    else:
        name = docs[doc_key][0]
        cnt, lo, hi = article_stats(ARTICLES_CACHE[lang].get(doc_key, {}))
        if cnt and lo and hi:
            stats_line = f"📊 Статей: *{cnt}*\n📌 Диапазон: *{lo}–{hi}*"
        else:
            stats_line = "📊 Данные ещё загружаются..."
        text = (
            f"✅ Выбран документ: *{name}*\n\n"
            f"{stats_line}\n\n"
            "Введите номер статьи (например, 15).\n\n"
            "Сменить: кнопка *📚 Меню* внизу."
        )

    await callback.message.edit_text(text, parse_mode="Markdown")
    await callback.answer()


@dp.message()
async def search(message: types.Message):
    query = message.text.strip()
    if not query.isdigit():
        await message.answer("Введите номер статьи цифрами. Кнопка *📚 Меню* — выбрать документ.")
        return

    lang = user_lang(message.from_user.id)
    if not ARTICLES_CACHE[lang]:
        await message.answer("⏳ Загружаю законы, подождите 10–20 секунд...")
        await load_all()
        if not ARTICLES_CACHE[lang]:
            await message.answer("❌ Не удалось загрузить файлы для этого языка.")
            return

    docs = LANG_FILES[lang]
    choice = USER_CHOICE.get(message.from_user.id, "all")
    docs_to_search = list(docs.keys()) if choice == "all" else [choice]

    found_any = False
    for doc_key in docs_to_search:
        doc_name = docs[doc_key][0]
        articles = ARTICLES_CACHE[lang].get(doc_key, {})
        if query in articles:
            found_any = True
            full = f"📖 {doc_name}, статья {query}:\n\n{articles[query]}"
            for part in split_long(full):
                await message.answer(part)
            await asyncio.sleep(0.3)

    if not found_any:
        if choice == "all":
            await message.answer(
                f"❌ Статья {query} не найдена ни в одном из документов.\n"
                f"Кнопка *📚 Меню* — выбрать документ."
            )
        else:
            cnt, lo, hi = article_stats(ARTICLES_CACHE[lang].get(choice, {}))
            name = docs[choice][0]
            if lo and hi:
                await message.answer(
                    f"❌ Статья {query} не найдена в документе «{name}».\n"
                    f"В этом документе статьи с *{lo}* по *{hi}*.",
                    parse_mode="Markdown",
                )
            else:
                await message.answer(
                    f"❌ Статья {query} не найдена в документе «{name}».\n"
                    f"Кнопка *📚 Меню* — сменить документ."
                )


async def main():
    await load_all()
    await dp.start_polling(bot)


def run_bot():
    asyncio.run(main())


threading.Thread(target=run_flask, daemon=True).start()
run_bot()
