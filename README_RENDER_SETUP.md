# XAUUSD No-Key Stable Bot

Uses a free public gold price endpoint and Telegram reply-keyboard buttons.

## Render
- Type: Web Service
- Build: `pip install -r requirements.txt`
- Start: `python main.py`
- Health check: `/healthz`

## Environment Variables
- TELEGRAM_BOT_TOKEN
- TELEGRAM_ADMIN_USER_ID
- ALERT_INTERVAL_SECONDS=900
- DAILY_SUMMARY_HOUR_UTC=18
- PYTHON_VERSION=3.11.11
