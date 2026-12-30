# 🥀 Dark Rose Bot

Interactive procedural **3D text rose** for **Telegram Mini Apps** (Inline Mode directly in private chats) + Python **GIF / PNG renderer**.

<p align="center">
  <img src="dark_rose.gif" alt="Dark 3D Text Rose Demo" width="380" />
</p>

🔗 **Live 3D Mini App Demo:** https://daloxan.github.io/dark-rose-bot/  
*(Drag to rotate · Tap to pulse · Double-tap to hide controls · Supports `?phrase=...&title=...&theme=obsidian`)*

---

## Features
- **3D Procedural Geometry:** 4 concentric petal layers (22 sculpted curved petals + stem), real-time 3D surface normals, depth-buffer crease shading, and two-pass velvet bloom — rendered purely with text characters.
- **4 Dark Themes:** `obsidian` (deep dark-red velvet), `midnight` (dark plum), `silver` (obsidian monochrome), and `crimson` (neon ruby).
- **Telegram Mini App (`docs/index.html`):** zero-dependency single-file 60 FPS Canvas renderer that runs natively inside Telegram via Direct Link (`startapp` payload support).
- **Telegram Inline Bot (`bot.py`):** built with `aiogram 3` — type `@your_bot your text | top title` in any private chat to send an interactive button that opens the 3D rose right over the chat without leaving Telegram.
- **Standalone Python Renderer (`bloom.py`):** vectorized `NumPy` + `Pillow` renderer for generating custom PNG stills and looped GIF animations directly in chat or from CLI.

## Project Structure
```text
dark-rose-bot/
├── bloom.py                    # 3D procedural rose math + PNG/GIF renderer (NumPy + Pillow)
├── bot.py                      # Telegram bot (aiogram 3): Inline Mode, Mini App & GIF generator
├── docs/index.html             # Live 60 FPS Telegram Mini App (GitHub Pages root)
├── botfather_cover_640x360.png # 640x360 cover image for @BotFather /newapp
├── .env.example                # Environment variables template
├── requirements.txt
└── Start_Bot.bat
```

## Quick Start

### 1. Local CLI Render (PNG / GIF)
```bash
pip install numpy Pillow
python bloom.py --theme obsidian --phrase "для•тебя" --title "для тебя:" --out-gif dark_rose.gif
```

### 2. Telegram Bot & Inline Mini App Setup
1. Open `@BotFather`:
   - `/newbot` → copy `BOT_TOKEN`.
   - `/newapp` → select your bot → upload `botfather_cover_640x360.png` → `/empty` for GIF → set Web App URL to `https://daloxan.github.io/dark-rose-bot/` → set Short Name (e.g. `rose`). Save the direct link `https://t.me/<your_bot>/rose`.
   - `/setinline` → enable inline mode for your bot.
2. Copy `.env.example` to `.env` and fill in `BOT_TOKEN`, `WEBAPP_URL`, and `MINIAPP_LINK`.
3. Install dependencies and run:
   ```bash
   pip install -r requirements.txt
   python bot.py
   ```
4. In any private chat type:
   - `@your_bot`
   - `@your_bot your phrase`
   - `@your_bot your phrase | top title`
