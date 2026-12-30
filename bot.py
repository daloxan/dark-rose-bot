"""
bot.py — Telegram-бот «Dark Rose» (aiogram 3) с Inline-режимом для ЛС!

Как работает в ЛС (Вариант Б):
  В любой личке пишешь:
    @имя_бота                 -> тёмно-красная роза «для•тебя»
    @имя_бота люблю тебя      -> роза из твоей фразы
    @имя_бота фраза | подпись -> свой текст лепестков + своя подпись сверху
  Отправляется аккуратное сообщение с кнопкой «🥀 Открыть».
  При нажатии на кнопку Telegram открывает 3D-розу ПРЯМО ВНУТРИ ПРИЛОЖЕНИЯ (Direct Link Mini App),
  без перехода в браузер!

Также в диалоге с самим ботом (/start) можно менять настройки и рендерить GIF-анимацию прямо в чат.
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
    """Простая загрузка .env без лишних зависимостей."""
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
# Direct Link вида https://t.me/<твой_бот>/<short_name> (выдаёт @BotFather после /newapp)
MINIAPP_LINK = os.getenv("MINIAPP_LINK", "").strip().rstrip("/")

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
    """Кодирует параметры розы в URL-safe base64 для ?startapp=... (до 512 символов)."""
    payload = json.dumps({"p": phrase, "t": title, "th": theme}, ensure_ascii=False, separators=(",", ":"))
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")


def build_webapp_url(phrase: str, title: str, theme: str) -> str:
    if not WEBAPP_URL:
        return ""
    q = urlencode({"phrase": phrase, "title": title, "theme": theme})
    sep = "&" if "?" in WEBAPP_URL else "?"
    return f"{WEBAPP_URL}{sep}{q}"


def build_direct_miniapp_url(phrase: str, title: str, theme: str) -> str:
    """Direct Link Mini App — открывается прямо поверх ЛС внутри Telegram по кнопке в Inline-режиме."""
    if not MINIAPP_LINK:
        return ""
    param = encode_startapp(phrase, title, theme)
    return f"{MINIAPP_LINK}?startapp={param}"


def main_menu_kb(phrase: str, title: str, theme: str) -> InlineKeyboardMarkup:
    rows = []

    url = build_webapp_url(phrase, title, theme)
    if url:
        rows.append([
            InlineKeyboardButton(
                text="🥀 Открыть 3D-розу в Telegram",
                web_app=WebAppInfo(url=url),
            )
        ])

    if MINIAPP_LINK:
        # Если стоят значения по умолчанию — подставляем пустой запрос, чтобы сразу всплыла чистая карточка
        inline_prefill = "" if (phrase == "для•тебя" and title == "для тебя:") else f"{phrase.replace('•', ' ')} | {title}".strip(" |")
        rows.append([
            InlineKeyboardButton(
                text="💌 Отправить в ЛС (выбрать чат)",
                switch_inline_query=inline_prefill,
            )
        ])

    rows.append([
        InlineKeyboardButton(text="🎞 Сгенерировать GIF в чат", callback_data="make_gif"),
    ])
    rows.append([
        InlineKeyboardButton(text="✍️ Текст лепестков", callback_data="edit_phrase"),
        InlineKeyboardButton(text="🏷 Подпись сверху", callback_data="edit_title"),
    ])

    theme_keys = list(THEMES.keys())
    for i in range(0, len(theme_keys), 2):
        row = []
        for k in theme_keys[i : i + 2]:
            mark = "✅ " if k == theme else ""
            row.append(
                InlineKeyboardButton(
                    text=f"{mark}{THEME_LABELS[k]}",
                    callback_data=f"theme:{k}",
                )
            )
        rows.append(row)

    return InlineKeyboardMarkup(inline_keyboard=rows)


async def get_settings(state: FSMContext) -> tuple[str, str, str]:
    data = await state.get_data()
    return (
        data.get("phrase", "для•тебя"),
        data.get("title", "для тебя:"),
        data.get("theme", "obsidian"),
    )


def format_status(phrase: str, title: str, theme: str, bot_username: str = "your_bot") -> str:
    notes = []
    if not WEBAPP_URL:
        notes.append("• Задай `WEBAPP_URL` в `.env` (ссылка Netlify / GitHub Pages) — появится кнопка 3D Mini App.")
    if not MINIAPP_LINK:
        notes.append("• Задай `MINIAPP_LINK` в `.env` (`https://t.me/имя_бота/rose` после `/newapp`) — заработает отправка кнопкой в ЛС.")
    hint = (
        ("\n\n" + "\n".join(notes))
        if notes
        else f"\n\nЧтобы отправить в ЛС одной кнопкой — жми «Отправить в ЛС» (или пиши `@{bot_username} ` в чате) и **кликни по всплывшей карточке** (не жми Enter!)."
    )
    return (
        "🥀 **Dark Rose Bot**\n\n"
        f"• **Текст в лепестках:** `{phrase}`\n"
        f"• **Подпись сверху:** `{title or 'без подписи'}`\n"
        f"• **Оттенок:** {THEME_LABELS.get(theme, theme)}"
        f"{hint}"
    )


@router.inline_query()
async def inline_rose_query(inline_query: InlineQuery):
    """
    Inline-режим в ЛС:
      @bot                     -> phrase='для•тебя', title='для тебя:'
      @bot я тебя люблю        -> phrase='я•тебя•люблю', title='для тебя:'
      @bot люблю | навсегда:   -> phrase='люблю', title='навсегда:'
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
        # Приоритет — нативный Direct Link Mini App (открывается прямо внутри Telegram поверх ЛС!)
        target_url = build_direct_miniapp_url(phrase, title_raw, theme_key) or build_webapp_url(phrase, title_raw, theme_key)
        rid = hashlib.md5(f"{theme_key}:{phrase}:{title_raw}".encode("utf-8")).hexdigest()

        if target_url:
            kb = InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="🥀 Открыть", url=target_url)]]
            )
            msg_text = "🥀" if (not title_raw or title_raw == "для тебя:") else f"🥀 {title_raw}"
            desc = f"В чат улетит 🥀 и одна кнопка «Открыть» ({phrase})"
        else:
            kb = None
            msg_text = "⚠️ Сначала добавь MINIAPP_LINK в файл .env бота."
            desc = "Нужно заполнить MINIAPP_LINK в .env (из @BotFather -> /newapp)"

        results.append(
            InlineQueryResultArticle(
                id=rid,
                title=f"{label} — {phrase}",
                description=desc,
                input_message_content=InputTextMessageContent(message_text=msg_text),
                reply_markup=kb,
            )
        )

    await inline_query.answer(results, cache_time=5, is_personal=True)


@router.message(CommandStart())
@router.message(Command("rose"))
async def cmd_start(message: Message, state: FSMContext):
    await state.set_state(None)
    phrase, title, theme = await get_settings(state)
    me = await message.bot.get_me()
    await message.answer(
        format_status(phrase, title, theme, me.username or "your_bot"),
        parse_mode="Markdown",
        reply_markup=main_menu_kb(phrase, title, theme),
    )


@router.callback_query(F.data.startswith("theme:"))
async def cb_theme(call: CallbackQuery, state: FSMContext):
    new_theme = call.data.split(":", 1)[1]
    if new_theme in THEMES:
        await state.update_data(theme=new_theme)
    phrase, title, theme = await get_settings(state)
    await call.message.edit_text(
        format_status(phrase, title, theme),
        parse_mode="Markdown",
        reply_markup=main_menu_kb(phrase, title, theme),
    )
    await call.answer("Оттенок обновлён")


@router.callback_query(F.data == "edit_phrase")
async def cb_edit_phrase(call: CallbackQuery, state: FSMContext):
    await state.set_state(RoseForm.waiting_phrase)
    await call.message.answer(
        "Напиши фразу или имя для лепестков (например: `для тебя`, `люблю`). Пробелы станут точками `•`:"
    )
    await call.answer()


@router.callback_query(F.data == "edit_title")
async def cb_edit_title(call: CallbackQuery, state: FSMContext):
    await state.set_state(RoseForm.waiting_title)
    await call.message.answer(
        "Напиши подпись сверху над розой (или отправь `-`, чтобы убрать):"
    )
    await call.answer()


@router.message(RoseForm.waiting_phrase)
async def handle_phrase(message: Message, state: FSMContext):
    raw = (message.text or "").strip()[:32]
    if not raw:
        await message.answer("Нужен текст, попробуй ещё раз.")
        return
    await state.update_data(phrase=raw.replace(" ", "•"))
    await state.set_state(None)
    phrase, title, theme = await get_settings(state)
    await message.answer(
        format_status(phrase, title, theme),
        parse_mode="Markdown",
        reply_markup=main_menu_kb(phrase, title, theme),
    )


@router.message(RoseForm.waiting_title)
async def handle_title(message: Message, state: FSMContext):
    raw = (message.text or "").strip()[:48]
    title = "" if raw == "-" else raw
    await state.update_data(title=title)
    await state.set_state(None)
    phrase, title, theme = await get_settings(state)
    await message.answer(
        format_status(phrase, title, theme),
        parse_mode="Markdown",
        reply_markup=main_menu_kb(phrase, title, theme),
    )


@router.callback_query(F.data == "make_gif")
async def cb_make_gif(call: CallbackQuery, state: FSMContext):
    phrase, title, theme = await get_settings(state)
    await call.answer("Рендерю тёмную розу (~5 сек)...")
    wait_msg = await call.message.answer("🥀 Рендерю 3D-анимацию распускающейся тёмной розы...")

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
        gif_file = FSInputFile(tmp_path, filename="dark_rose.gif")
        await call.message.answer_animation(
            animation=gif_file,
            caption=title or "🥀",
        )
    finally:
        await wait_msg.delete()
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


async def main():
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "Не задан BOT_TOKEN! Заполни файл .env (скопируй из .env.example) и запусти снова."
        )
    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(router)
    logging.info("Dark Rose Bot запущен! WEBAPP_URL=%s | MINIAPP_LINK=%s", WEBAPP_URL or "-", MINIAPP_LINK or "-")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
