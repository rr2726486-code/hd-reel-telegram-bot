import os
import re
import uuid
import time
import shutil
import asyncio
import logging
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
import yt_dlp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

BOT_TOKEN = (os.getenv("BOT_TOKEN") or "9008256144:AAFiSyOvkjtOT0XuNb0RjFkyEWwynullBw4").strip()
KEEP_ALIVE_INTERVAL = int(os.getenv("KEEP_ALIVE_INTERVAL", "240"))

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

INSTA_REGEX = re.compile(
    r"(https?://(?:www\.)?instagram\.com/(?:reel|reels|p)/[A-Za-z0-9_-]+)"
)

PENDING_REELS = {}


def resolve_ffmpeg_location() -> str | None:
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception as e:
        logging.warning(f"imageio-ffmpeg not available: {e}")
    return None


FFMPEG_PATH = resolve_ffmpeg_location()


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"OK - Made by Suraj")

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()

    def log_message(self, format, *args):
        return


def start_health_server():
    port = int(os.getenv("PORT", "10000"))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()


def get_self_url() -> str:
    render_url = (os.getenv("RENDER_EXTERNAL_URL") or os.getenv("SELF_URL") or "").strip().rstrip("/")
    if render_url:
        return render_url
    port = os.getenv("PORT", "10000")
    return f"http://127.0.0.1:{port}"


def keep_alive_loop():
    target_url = get_self_url()
    time.sleep(15)
    while True:
        try:
            req = urllib.request.Request(f"{target_url}/", headers={"User-Agent": "KeepAlive-Made-By-Suraj"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                logging.info(f"Keep-alive ping {target_url} -> {resp.status}")
        except Exception as e:
            logging.warning(f"Keep-alive ping failed: {e}")
        time.sleep(KEEP_ALIVE_INTERVAL)


def start_keep_alive():
    thread = threading.Thread(target=keep_alive_loop, daemon=True)
    thread.start()


def get_format_for_quality(quality: str) -> str:
    if FFMPEG_PATH:
        if quality == "4k":
            return (
                "bestvideo[height<=2160]+bestaudio/"
                "best[acodec!=none][vcodec!=none][height<=2160]/"
                "bestvideo+bestaudio/best"
            )
        return (
            "bestvideo[height<=1080]+bestaudio/"
            "best[acodec!=none][vcodec!=none][height<=1080]/"
            "bestvideo+bestaudio/best"
        )
    # Fallback when ffmpeg is missing: strictly pick a single file that has BOTH audio and video
    return "best[acodec!=none][vcodec!=none][ext=mp4]/best[acodec!=none][vcodec!=none]/best[acodec!=none]"


def download_reel(url: str, output_path: str, quality: str = "1080") -> str:
    ydl_opts = {
        "outtmpl": output_path,
        "format": get_format_for_quality(quality),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "postprocessor_args": {"merger": ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]},
    }
    if FFMPEG_PATH:
        ydl_opts["ffmpeg_location"] = FFMPEG_PATH

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])
    return output_path


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_text = (
        "👋 Namaste! Mujhe kisi bhi public **Instagram Reel** ka link bhejein, "
        "aur neeche se **1080p** ya **4K** quality chunein.\n\n"
        "✨ *Made by Suraj*"
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text or not update.effective_user:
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
    user_id = update.effective_user.id
    PENDING_REELS[user_id] = clean_url

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🎬 1080p HD (With Audio)", callback_data="q:1080"),
            InlineKeyboardButton("🔥 4K Ultra HD (With Audio)", callback_data="q:4k"),
        ]
    ])

    await update.message.reply_text(
        "🎥 **Kis quality mein download karna hai?**\n\n✨ *Made by Suraj*",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )


async def handle_quality_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not update.effective_user:
        return

    await query.answer()
    data = query.data or ""
    if not data.startswith("q:"):
        return

    quality = data.split(":", 1)[1]
    user_id = update.effective_user.id
    clean_url = PENDING_REELS.get(user_id)

    if not clean_url:
        await query.edit_message_text("⚠️ Link expire ho gaya hai. Kripya dubara Instagram Reel ka link bhejein.")
        return

    label = "4K Ultra HD" if quality == "4k" else "1080p HD"
    await query.edit_message_text(f"⏳ **{label}** mein Reel (Audio merge ke saath) download ho rahi hai, thoda intezar karein...", parse_mode="Markdown")

    file_name = f"reel_{uuid.uuid4().hex}.mp4"

    try:
        await asyncio.to_thread(download_reel, clean_url, file_name, quality)

        if not os.path.exists(file_name):
            await query.edit_message_text("❌ Video download nahi ho payi. Shayad link private hai ya expire ho gaya hai.")
            return

        await query.edit_message_text(f"📤 **{label}** video Telegram par bhej raha hoon...", parse_mode="Markdown")

        with open(file_name, "rb") as video_file:
            await query.message.reply_video(
                video=video_file,
                caption=f"✅ Downloaded in **{label}** (With Audio)\n\n✨ *Made by Suraj*",
                parse_mode="Markdown",
                supports_streaming=True
            )

        await query.delete_message()

    except Exception as e:
        logging.error(f"Error downloading reel: {e}")
        await query.edit_message_text(
            "❌ Download fail ho gaya! Ho sakta hai account private ho, requested resolution available na ho, ya Instagram ne temporary limit lagayi ho."
        )
    finally:
        if os.path.exists(file_name):
            os.remove(file_name)


def main():
    if not BOT_TOKEN:
        print("ERROR: BOT_TOKEN missing hai!")
        return

    logging.info(f"FFmpeg binary resolved at: {FFMPEG_PATH}")
    start_health_server()
    start_keep_alive()

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(handle_quality_button, pattern=r"^q:"))

    print("Bot chalu ho gaya hai... Made by Suraj")
    app.run_polling()


if __name__ == "__main__":
    main()
