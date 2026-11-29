import os
import re
import uuid
import asyncio
import logging
import yt_dlp
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

DEFAULT_TOKEN = "9008256144:AAFiSyOvkjtOT0XuNb0RjFkyEWwynullBw4"
BOT_TOKEN = (os.getenv("BOT_TOKEN") or DEFAULT_TOKEN).strip()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

INSTA_REGEX = re.compile(
    r"(https?://(?:www\.)?instagram\.com/(?:reel|reels|p)/[A-Za-z0-9_-]+)"
)


def download_reel(url: str, output_path: str) -> str:
    ydl_opts = {
        "outtmpl": output_path,
        "format": "best[ext=mp4]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])
    return output_path


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_text = (
        "👋 Namaste! Mujhe kisi bhi public **Instagram Reel** ka link bhejein, "
        "main use High Quality mein download karke dunga.\n\n"
        "✨ *Made by Suraj*"
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    match = INSTA_REGEX.search(text)

    if not match:
        await update.message.reply_text(
            "⚠️ Kripya ek sahi Instagram Reel ka link bhejein.\n"
            "Example: `https://www.instagram.com/reel/...`",
            parse_mode="Markdown"
        )
        return

    clean_url = match.group(1)
    status_msg = await update.message.reply_text("⏳ High quality mein Reel download ho rahi hai, thoda intezar karein...")

    file_name = f"reel_{uuid.uuid4().hex}.mp4"

    try:
        await asyncio.to_thread(download_reel, clean_url, file_name)

        if not os.path.exists(file_name):
            await status_msg.edit_text("❌ Video download nahi ho payi. Shayad link private hai ya expire ho gaya hai.")
            return

        await status_msg.edit_text("📤 Telegram par bhej raha hoon...")

        with open(file_name, "rb") as video_file:
            await update.message.reply_video(
                video=video_file,
                caption="✅ Downloaded in High Quality\n\n✨ Made by Suraj",
                supports_streaming=True
            )

        await status_msg.delete()

    except Exception as e:
        logging.error(f"Error downloading reel: {e}")
        await status_msg.edit_text(
            "❌ Download fail ho gaya! Ho sakta hai account private ho ya Instagram ne temporary limit lagayi ho."
        )
    finally:
        if os.path.exists(file_name):
            os.remove(file_name)


def main():
    if not BOT_TOKEN:
        print("ERROR: BOT_TOKEN missing hai!")
        return

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("Bot chalu ho gaya hai... Made by Suraj")
    app.run_polling()


if __name__ == "__main__":
    main()
