"""
bot.py — Telegram-бот «Dark Rose» (aiogram 3)

Максимально чистый интерфейс:
  • /start           -> отправляет 🥀 и ОДНУ кнопку «обожаю тебя» (открывает 3D-розу в Telegram)
  • Inline (@бот в ЛС) -> отправляет 🥀 и ОДНУ кнопку «обожаю тебя» (Direct Link Mini App поверх ЛС)
  • /settings        -> скрытое меню настроек (текст лепестков, подпись, оттенки и рендер GIF)
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import tempfile
from pathlib import Path
from urllib.parse import urlencode

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
    Message,
    WebAppInfo,
)

from bloom import THEMES, render_gif

logging.basicConfig(level=logging.INFO)
router = Router()

BASE_DIR = Path(__file__).resolve().parent


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


load_dotenv(BASE_DIR / ".env")

WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
MINIAPP_LINK = os.getenv("MINIAPP_LINK", "").strip().rstrip("/")
BUTTON_TEXT = os.getenv("BUTTON_TEXT", "обожаю тебя").strip() or "обожаю тебя"

THEME_LABELS = {
    "obsidian": "🥀 Тёмно-красная",
    "midnight": "🔮 Тёмная сливовая",
    "silver": "🖤 Чёрно-серебряная",
    "crimson": "🌹 Неоновый рубин",
}


class RoseForm(StatesGroup):
    waiting_phrase = State()
    waiting_title = State()


def encode_startapp(phrase: str, title: str, theme: str) -> str:
    payload = json.dumps({"p": phrase, "t": title, "th": theme}, ensure_ascii=False, separators=(",", ":"))
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")


def build_webapp_url(phrase: str, title: str, theme: str) -> str:
    if not WEBAPP_URL:
        return ""
    q = urlencode({"phrase": phrase, "title": title, "theme": theme})
    sep = "&" if "?" in WEBAPP_URL else "?"
    return f"{WEBAPP_URL}{sep}{q}"


def build_direct_miniapp_url(phrase: str, title: str, theme: str) -> str:
    if not MINIAPP_LINK:
        return ""
    param = encode_startapp(phrase, title, theme)
    return f"{MINIAPP_LINK}?startapp={param}"


def single_open_kb(phrase: str, title: str, theme: str) -> InlineKeyboardMarkup:
    url = build_webapp_url(phrase, title, theme)
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text=BUTTON_TEXT, web_app=WebAppInfo(url=url))
        ]]
    )


def settings_kb(phrase: str, title: str, theme: str) -> InlineKeyboardMarkup:
    rows = []
    url = build_webapp_url(phrase, title, theme)
    if url:
        rows.append([InlineKeyboardButton(text=BUTTON_TEXT, web_app=WebAppInfo(url=url))])
    rows.append([InlineKeyboardButton(text="🎞 Сгенерировать GIF", callback_data="make_gif")])
    rows.append([
        InlineKeyboardButton(text="✍️ Текст лепестков", callback_data="edit_phrase"),
        InlineKeyboardButton(text="🏷 Подпись сверху", callback_data="edit_title"),
    ])
    theme_keys = list(THEMES.keys())
    for i in range(0, len(theme_keys), 2):
        row = []
        for k in theme_keys[i : i + 2]:
            mark = "✅ " if k == theme else ""
            row.append(InlineKeyboardButton(text=f"{mark}{THEME_LABELS[k]}", callback_data=f"theme:{k}"))
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def get_settings(state: FSMContext) -> tuple[str, str, str]:
    data = await state.get_data()
    return (
        data.get("phrase", "для•тебя"),
        data.get("title", "для тебя:"),
        data.get("theme", "obsidian"),
    )


@router.inline_query()
async def inline_rose_query(inline_query: InlineQuery):
    """
    В любом ЛС пишешь @бот (или @бот свой текст | подпись) ->
    в чат отправляется 🥀 и ОДНА кнопка «обожаю тебя».
    """
    q = (inline_query.query or "").strip()
    if "|" in q:
        left, right = q.split("|", 1)
        phrase_raw = left.strip()[:32] or "для•тебя"
        title_raw = right.strip()[:48]
    elif q:
        phrase_raw = q[:32]
        title_raw = "для тебя:"
    else:
        phrase_raw = "для•тебя"
        title_raw = "для тебя:"

    phrase = phrase_raw.replace(" ", "•")

    results = []
    for theme_key, label in THEME_LABELS.items():
        target_url = build_direct_miniapp_url(phrase, title_raw, theme_key) or build_webapp_url(phrase, title_raw, theme_key)
        rid = hashlib.md5(f"{theme_key}:{phrase}:{title_raw}".encode("utf-8")).hexdigest()

        kb = (
            InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text=BUTTON_TEXT, url=target_url)]]
            )
            if target_url
            else None
        )
        results.append(
            InlineQueryResultArticle(
                id=rid,
                title=f"{label} — «{BUTTON_TEXT}»",
                description=f"Отправит в чат кнопку «{BUTTON_TEXT}» ({phrase})",
                input_message_content=InputTextMessageContent(message_text="🥀"),
                reply_markup=kb,
            )
        )

    await inline_query.answer(results, cache_time=1, is_personal=True)


@router.message(CommandStart())
@router.message(Command("rose"))
async def cmd_start(message: Message, state: FSMContext):
    await state.set_state(None)
    phrase, title, theme = await get_settings(state)
    await message.answer("🥀", reply_markup=single_open_kb(phrase, title, theme))


@router.message(Command("settings"))
async def cmd_settings(message: Message, state: FSMContext):
    await state.set_state(None)
    phrase, title, theme = await get_settings(state)
    await message.answer(
        f"Настройки розы:\n• Лепестки: `{phrase}`\n• Подпись: `{title or 'нет'}`\n• Оттенок: {THEME_LABELS.get(theme, theme)}",
        parse_mode="Markdown",
        reply_markup=settings_kb(phrase, title, theme),
    )


@router.callback_query(F.data.startswith("theme:"))
async def cb_theme(call: CallbackQuery, state: FSMContext):
    new_theme = call.data.split(":", 1)[1]
    if new_theme in THEMES:
        await state.update_data(theme=new_theme)
    phrase, title, theme = await get_settings(state)
    await call.message.edit_text(
        f"Настройки розы:\n• Лепестки: `{phrase}`\n• Подпись: `{title or 'нет'}`\n• Оттенок: {THEME_LABELS.get(theme, theme)}",
        parse_mode="Markdown",
        reply_markup=settings_kb(phrase, title, theme),
    )
    await call.answer("Готово")


@router.callback_query(F.data == "edit_phrase")
async def cb_edit_phrase(call: CallbackQuery, state: FSMContext):
    await state.set_state(RoseForm.waiting_phrase)
    await call.message.answer("Введи текст для лепестков:")
    await call.answer()


@router.callback_query(F.data == "edit_title")
async def cb_edit_title(call: CallbackQuery, state: FSMContext):
    await state.set_state(RoseForm.waiting_title)
    await call.message.answer("Введи подпись сверху (или `-`, чтобы убрать):")
    await call.answer()


@router.message(RoseForm.waiting_phrase)
async def handle_phrase(message: Message, state: FSMContext):
    raw = (message.text or "").strip()[:32]
    if not raw:
        return
    await state.update_data(phrase=raw.replace(" ", "•"))
    await state.set_state(None)
    phrase, title, theme = await get_settings(state)
    await message.answer("🥀", reply_markup=single_open_kb(phrase, title, theme))


@router.message(RoseForm.waiting_title)
async def handle_title(message: Message, state: FSMContext):
    raw = (message.text or "").strip()[:48]
    await state.update_data(title="" if raw == "-" else raw)
    await state.set_state(None)
    phrase, title, theme = await get_settings(state)
    await message.answer("🥀", reply_markup=single_open_kb(phrase, title, theme))


@router.callback_query(F.data == "make_gif")
async def cb_make_gif(call: CallbackQuery, state: FSMContext):
    phrase, title, theme = await get_settings(state)
    await call.answer("Рендерю GIF (~5 сек)...")
    wait_msg = await call.message.answer("🥀 Рендерю GIF...")
    tmp_path = Path(tempfile.gettempdir()) / f"dark_rose_{call.from_user.id}.gif"
    try:
        await asyncio.to_thread(
            render_gif,
            tmp_path,
            phrase=phrase,
            title=title,
            theme_name=theme,
            frames_count=34,
            width=540,
            height=660,
            fps=16,
        )
        await call.message.answer_animation(FSInputFile(tmp_path, filename="dark_rose.gif"), caption=title or "🥀")
    finally:
        await wait_msg.delete()
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


async def main():
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Не задан BOT_TOKEN в .env")
    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(router)
    logging.info("Dark Rose Bot запущен! BUTTON_TEXT=%s | MINIAPP_LINK=%s", BUTTON_TEXT, MINIAPP_LINK or "-")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
