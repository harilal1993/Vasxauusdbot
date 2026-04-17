from __future__ import annotations
import logging
import os
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from dotenv import load_dotenv
from telegram import Update, ReplyKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from assistant import (
    format_signal_text,
    prediction_text,
    summary_text,
    screenshot_reply,
)
from chart_generator import render_signal_chart
from security import SimpleSecurity
from signal_engine import generate_signal
from storage import JsonStorage

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ALERT_INTERVAL_SECONDS = int(os.getenv("ALERT_INTERVAL_SECONDS", "900"))
DAILY_SUMMARY_HOUR_UTC = int(os.getenv("DAILY_SUMMARY_HOUR_UTC", "18"))
PORT = int(os.getenv("PORT", "10000"))

storage = JsonStorage()
security = SimpleSecurity()

KEYBOARD = ReplyKeyboardMarkup(
    [["Now", "Prediction"], ["Summary", "Chart 30m"], ["Pause", "Resume"]],
    resize_keyboard=True
)

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/healthz"):
            self.send_response(200)
            self.send_header("Content-type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        return

def run_health_server():
    server = HTTPServer(("0.0.0.0", PORT), HealthHandler)
    logger.info("Health server listening on port %s", PORT)
    server.serve_forever()

def state():
    return storage.load()

def allowed(update: Update) -> bool:
    user = update.effective_user.id if update.effective_user else None
    if not security.is_admin(user):
        return False
    return security.rate_limit_ok(user)

async def reject(update: Update) -> None:
    if update.message:
        await update.message.reply_text("Unauthorized or too many requests.")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    await update.message.reply_text(
        "XAUUSD bot is running. Use commands or the buttons below.",
        reply_markup=KEYBOARD,
    )

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    s = state()
    await update.message.reply_text(
        f"Paused: {s.get('paused', False)}\n"
        f"Preferred timeframe: {s.get('preferred_timeframe', '30m')}\n"
        f"Alert interval: {ALERT_INTERVAL_SECONDS} sec",
        reply_markup=KEYBOARD,
    )

async def timeframe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    if not context.args or context.args[0] not in {"1m", "5m", "15m", "30m", "1h", "4h"}:
        await update.message.reply_text("Use like: /timeframe 30m", reply_markup=KEYBOARD)
        return
    s = state()
    s["preferred_timeframe"] = context.args[0]
    storage.save(s)
    await update.message.reply_text(f"Preferred timeframe saved: {context.args[0]}", reply_markup=KEYBOARD)

async def pause(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    s = state()
    s["paused"] = True
    storage.save(s)
    await update.message.reply_text("Alerts paused.", reply_markup=KEYBOARD)

async def resume(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    s = state()
    s["paused"] = False
    storage.save(s)
    await update.message.reply_text("Alerts resumed.", reply_markup=KEYBOARD)

async def now_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    tf = state().get("preferred_timeframe", "30m")
    sig = generate_signal(tf)
    await update.message.reply_text(format_signal_text(sig), reply_markup=KEYBOARD)

async def prediction_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    tf = state().get("preferred_timeframe", "30m")
    sig = generate_signal(tf)
    await update.message.reply_text(prediction_text(sig), reply_markup=KEYBOARD)

async def summary_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    tf = state().get("preferred_timeframe", "30m")
    await update.message.reply_text(summary_text(tf), reply_markup=KEYBOARD)

async def chart_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    tf = "30m"
    if context.args:
        tf = context.args[0].strip().lower()
    if tf not in {"1m", "5m", "15m", "30m", "1h", "4h"}:
        await update.message.reply_text("Supported: 1m, 5m, 15m, 30m, 1h, 4h", reply_markup=KEYBOARD)
        return
    try:
        sig = generate_signal(tf)
        await update.message.chat.send_action(action=ChatAction.UPLOAD_PHOTO)
        img = render_signal_chart(sig)
        with open(img, "rb") as f:
            await update.message.reply_photo(photo=f, caption=f"XAUUSD {tf} chart ready.", reply_markup=KEYBOARD)
    except Exception as e:
        logger.exception("Chart failed")
        await update.message.reply_text(f"Chart failed: {e}", reply_markup=KEYBOARD)

async def screenshot_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    caption = update.message.caption or ""
    await update.message.reply_text(screenshot_reply(caption), reply_markup=KEYBOARD)

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allowed(update):
        await reject(update)
        return
    text = (update.message.text or "").strip().lower()
    if text == "now":
        await now_cmd(update, context)
    elif text == "prediction":
        await prediction_cmd(update, context)
    elif text == "summary":
        await summary_cmd(update, context)
    elif text == "chart 30m":
        context.args = ["30m"]
        await chart_cmd(update, context)
    elif text == "pause":
        await pause(update, context)
    elif text == "resume":
        await resume(update, context)
    elif text.startswith("timeframe "):
        context.args = [text.split(" ", 1)[1].strip()]
        await timeframe_cmd(update, context)
    else:
        await update.message.reply_text("Use buttons or /start", reply_markup=KEYBOARD)

async def periodic_alerts(context: ContextTypes.DEFAULT_TYPE) -> None:
    s = state()
    if s.get("paused", False):
        return
    admin_id = os.getenv("TELEGRAM_ADMIN_USER_ID")
    if not admin_id:
        return
    try:
        tf = s.get("preferred_timeframe", "30m")
        sig = generate_signal(tf)
        await context.bot.send_message(chat_id=int(admin_id), text=prediction_text(sig))
        logger.info("XAU alert sent successfully")
    except Exception:
        logger.exception("XAU alert failed")

async def daily_summary_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    admin_id = os.getenv("TELEGRAM_ADMIN_USER_ID")
    if not admin_id:
        return
    s = state()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if s.get("daily_summary_sent_date") == today:
        return
    if datetime.now(timezone.utc).hour < DAILY_SUMMARY_HOUR_UTC:
        return
    try:
        text = summary_text(s.get("preferred_timeframe", "30m"))
        await context.bot.send_message(chat_id=int(admin_id), text=text)
        s["daily_summary_sent_date"] = today
        storage.save(s)
    except Exception:
        logger.exception("Daily summary job failed")

def main() -> None:
    if not TOKEN:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN")
    threading.Thread(target=run_health_server, daemon=True).start()
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("now", now_cmd))
    app.add_handler(CommandHandler("prediction", prediction_cmd))
    app.add_handler(CommandHandler("summary", summary_cmd))
    app.add_handler(CommandHandler("chart", chart_cmd))
    app.add_handler(CommandHandler("pause", pause))
    app.add_handler(CommandHandler("resume", resume))
    app.add_handler(CommandHandler("timeframe", timeframe_cmd))
    app.add_handler(MessageHandler(filters.PHOTO, screenshot_handler))
    app.add_handler(MessageHandler(filters.Document.IMAGE, screenshot_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    if app.job_queue:
        app.job_queue.run_repeating(periodic_alerts, interval=ALERT_INTERVAL_SECONDS, first=60)
        app.job_queue.run_repeating(daily_summary_job, interval=3600, first=600)

    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
