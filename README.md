# YASINE STORE
Telegram digital store bot (Webhook / Render Web Service).

Build command: `pip install -r requirements.txt`
Start command: `python bot.py`

Required Render environment variables:
- `BOT_TOKEN`: token from @BotFather
- `ADMIN_ID`: your numeric Telegram user ID (not username)
- `WEBHOOK_SECRET`: long random secret
Optional:
- `SUPPORT_USERNAME`: defaults to `hway97ab`

Features: Arabic storefront, lawful digital product categories, wallet, referral links, Telegram Stars invoice (70 XTR credits 0.5 points after successful payment), recent top-up history, admin stats.

Important: free Render services may sleep. SQLite on an ephemeral filesystem can be lost on redeploy/restart; configure persistent storage or managed PostgreSQL before relying on real balances. Referral rewards are granted once for each newly registered account; add anti-abuse checks before public launch. Only offer lawful digital goods and services.
