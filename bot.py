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
DEFAULT_CHAT_TEXT = os.getenv("DEFAULT_CHAT_TEXT", "для тебя 🌹").strip() or "для тебя 🌹"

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
    В любом ЛС:
      @бот                                -> над кнопкой «для тебя 🌹», лепестки «для•тебя»
      @бот твой текст сообщения           -> над кнопкой ровно твой текст! (2 варианта: лепестки «для•тебя» или твой же текст)
      @бот текст в чат | текст в лепестках -> отдельно текст над кнопкой и текст внутри лепестков
    """
    q = (inline_query.query or "").strip()
    if "|" in q:
        left, right = q.split("|", 1)
        chat_text = left.strip()[:200] or DEFAULT_CHAT_TEXT
        custom_phrase = right.strip()[:32] or "для•тебя"
        has_custom_split = True
    elif q:
        chat_text = q[:200]
        custom_phrase = q[:32]
        has_custom_split = False
    else:
        chat_text = DEFAULT_CHAT_TEXT
        custom_phrase = "для•тебя"
        has_custom_split = False

    results = []

    def add_card(card_id: str, title_label: str, desc: str, msg_text: str, phrase_str: str, top_title: str, theme_key: str):
        clean_p = phrase_str.replace(" ", "•")
        target_url = build_direct_miniapp_url(clean_p, top_title, theme_key) or build_webapp_url(clean_p, top_title, theme_key)
        kb = (
            InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text=BUTTON_TEXT, url=target_url)]]
            )
            if target_url
            else None
        )
        rid = hashlib.md5(f"{card_id}:{msg_text}:{clean_p}:{top_title}:{theme_key}".encode("utf-8")).hexdigest()
        results.append(
            InlineQueryResultArticle(
                id=rid,
                title=title_label,
                description=desc,
                input_message_content=InputTextMessageContent(message_text=msg_text),
                reply_markup=kb,
            )
        )

    if q and not has_custom_split:
        # 1) В чат идёт твой текст, лепестки — классика «для•тебя»
        add_card(
            "obs_default_petals",
            f"🌹 Тёмно-красная · «{chat_text[:28]}»",
            f"Над кнопкой: {chat_text[:40]} · Лепестки: для•тебя",
            chat_text,
            "для•тебя",
            "для тебя:",
            "obsidian",
        )
        # 2) В чат идёт твой текст, и сами лепестки сложены из него же
        add_card(
            "obs_same_petals",
            f"🖤 Тёмно-красная (твой текст и в лепестках)",
            f"Над кнопкой и внутри розы: {custom_phrase}",
            chat_text,
            custom_phrase,
            "для тебя:",
            "obsidian",
        )
        # 3-4) Альтернативные тёмные оттенки с твоим текстом над кнопкой
        add_card("mid_custom", f"🔮 Тёмная сливовая · «{chat_text[:28]}»", f"Над кнопкой: {chat_text[:40]}", chat_text, "для•тебя", "для тебя:", "midnight")
        add_card("sil_custom", f"🩶 Чёрно-серебряная · «{chat_text[:28]}»", f"Над кнопкой: {chat_text[:40]}", chat_text, "для•тебя", "для тебя:", "silver")
    else:
        for theme_key, label in THEME_LABELS.items():
            add_card(
                f"std_{theme_key}",
                f"{label} · «{chat_text[:28]}»",
                f"Над кнопкой: {chat_text[:36]} · Лепестки: {custom_phrase.replace(' ', '•')}",
                chat_text,
                custom_phrase,
                "для тебя:",
                theme_key,
            )

    await inline_query.answer(results, cache_time=1, is_personal=True)


@router.message(CommandStart())
@router.message(Command("rose"))
async def cmd_start(message: Message, state: FSMContext):
    await state.set_state(None)
    phrase, title, theme = await get_settings(state)
    await message.answer(DEFAULT_CHAT_TEXT, reply_markup=single_open_kb(phrase, title, theme))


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
