import os
import sqlite3
import logging
from decimal import Decimal
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

logging.basicConfig(level=logging.INFO)
TOKEN = os.environ["BOT_TOKEN"].strip()
ADMIN_ID = int(os.environ["ADMIN_ID"])
DB_PATH = os.getenv("DB_PATH", "store.db")
WEBHOOK_PATH = "/telegram-webhook"
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "replace-with-a-long-random-secret")
REFERRAL_REWARD = Decimal("0.005")
STAR_PRICE = 70
STAR_CREDIT = Decimal("0.5")

bot = Bot(TOKEN)
dp = Dispatcher()

PRODUCTS = [
    ("design", "🎨 تصاميم وشعارات رقمية", "تصميم شعارات وبطاقات رقمية حسب الطلب."),
    ("bots", "🤖 بوتات Telegram", "إنشاء وتخصيص بوتات إدارة وخدمة عملاء."),
    ("tools", "📱 أدوات إدارة Telegram", "قوالب وأدوات تنظيم وإدارة المجموعات."),
    ("security", "🔐 خدمات حماية الحسابات", "إرشادات وإعدادات حماية الحسابات."),
    ("virtual", "💎 أرقام افتراضية قانونية", "خدمات أرقام افتراضية وفق شروط المزود والقوانين المحلية.")
]

def db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY, username TEXT, balance TEXT NOT NULL DEFAULT '0',
            referred_by INTEGER, referrals INTEGER NOT NULL DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS payments(
            charge_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, stars INTEGER NOT NULL,
            credit TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")

def fmt(v):
    return f"{Decimal(v):.3f}".rstrip("0").rstrip(".")

def get_user(uid):
    with db() as c:
        return c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()

def menu():
    k = InlineKeyboardBuilder()
    for label, data in [("🛍️ المتجر", "products"), ("💰 محفظتي", "balance"),
                        ("⭐ شحن النجوم", "topup"), ("🎁 الإحالات", "referral"),
                        ("📜 سجل العمليات", "history"), ("🆘 الدعم الفني", "support")]:
        k.button(text=label, callback_data=data)
    k.adjust(2, 2, 2)
    return k.as_markup()

def is_admin(uid):
    return uid == ADMIN_ID

@dp.message(CommandStart())
async def start(m: Message):
    uid = m.from_user.id
    uname = m.from_user.username or ""
    args = (m.text or "").split(maxsplit=1)
    ref = None
    if len(args) == 2 and args[1].startswith("ref"):
        try: ref = int(args[1][3:])
        except ValueError: pass
    with db() as c:
        exists = c.execute("SELECT user_id FROM users WHERE user_id=?", (uid,)).fetchone()
        if not exists:
            valid = ref if ref and ref != uid and c.execute(
                "SELECT user_id FROM users WHERE user_id=?", (ref,)).fetchone() else None
            c.execute("INSERT INTO users(user_id,username,referred_by) VALUES(?,?,?)", (uid, uname, valid))
            if valid:
                r = c.execute("SELECT balance FROM users WHERE user_id=?", (valid,)).fetchone()
                c.execute("UPDATE users SET balance=?, referrals=referrals+1 WHERE user_id=?",
                          (str(Decimal(r["balance"]) + REFERRAL_REWARD), valid))
    await m.answer(
        "𓆩 𝐘𝐀𝐒𝐈𝐍𝐄 𝐒𝐓𝐎𝐑𝐄 𓆪\n"
        "✦ أهلاً بك في المتجر الرقمي ✦\n\n"
        "💎 منتجات رقمية وخدمات مشروعة.\n"
        "⭐ شحن آمن عبر Telegram Stars.\n"
        "🎁 اجمع مكافآت الإحالة.\n\nاختر من القائمة:",
        reply_markup=menu())

@dp.callback_query(F.data == "products")
async def products(call: CallbackQuery):
    k = InlineKeyboardBuilder()
    for key, title, desc in PRODUCTS:
        k.button(text=title, callback_data=f"product:{key}")
    k.button(text="⬅️ القائمة الرئيسية", callback_data="home")
    k.adjust(1)
    await call.message.edit_text("𓆩 🛍️ متجر YASINE 𓆪\n\nاختر قسماً لعرض تفاصيله:", reply_markup=k.as_markup())
    await call.answer()

@dp.callback_query(F.data.startswith("product:"))
async def product_detail(call: CallbackQuery):
    key = call.data.split(":", 1)[1]
    item = next((p for p in PRODUCTS if p[0] == key), None)
    if not item:
        await call.answer("القسم غير موجود", show_alert=True); return
    k = InlineKeyboardBuilder()
    k.button(text="🆘 طلب / استفسار", url=f"https://t.me/{os.getenv('SUPPORT_USERNAME','hway97ab').lstrip('@')}")
    k.button(text="⬅️ رجوع للمتجر", callback_data="products")
    k.adjust(1)
    await call.message.edit_text(f"{item[1]}\n\n{item[2]}\n\nللطلب تواصل مع الدعم.", reply_markup=k.as_markup())
    await call.answer()

@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.message.edit_text("𓆩 𝐘𝐀𝐒𝐈𝐍𝐄 𝐒𝐓𝐎𝐑𝐄 𓆪\nاختر الخدمة المطلوبة:", reply_markup=menu())
    await call.answer()

@dp.callback_query(F.data == "balance")
async def balance(call: CallbackQuery):
    u = get_user(call.from_user.id)
    await call.message.edit_text(f"💰 رصيدك الحالي: {fmt(u['balance'] if u else '0')} نقطة",
                                 reply_markup=menu())
    await call.answer()

@dp.callback_query(F.data == "referral")
async def referral(call: CallbackQuery):
    me = await bot.get_me()
    u = get_user(call.from_user.id)
    link = f"https://t.me/{me.username}?start=ref{call.from_user.id}"
    await call.message.edit_text(
        f"🎁 رابط الإحالة:\n{link}\n\n"
        f"مكافأة المستخدم الجديد المؤهل: {fmt(REFERRAL_REWARD)} نقطة.\n"
        f"عدد الإحالات: {u['referrals'] if u else 0}",
        reply_markup=menu(), disable_web_page_preview=True)
    await call.answer()

@dp.callback_query(F.data == "topup")
async def topup(call: CallbackQuery):
    await bot.send_invoice(call.from_user.id, title="شحن رصيد YASINE STORE",
        description="إضافة 0.5 نقطة إلى محفظتك",
        payload=f"store-topup-{call.from_user.id}-70", provider_token="",
        currency="XTR", prices=[LabeledPrice(label="70 Telegram Stars", amount=STAR_PRICE)])
    await call.answer()

@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    ok = q.invoice_payload == f"store-topup-{q.from_user.id}-70" and q.currency == "XTR" and q.total_amount == STAR_PRICE
    await q.answer(ok=ok, error_message=None if ok else "تعذر التحقق من عملية الدفع.")

@dp.message(F.successful_payment)
async def payment_done(m: Message):
    p = m.successful_payment
    if p.currency != "XTR" or p.total_amount != STAR_PRICE: return
    uid, charge = m.from_user.id, p.telegram_payment_charge_id
    with db() as c:
        if c.execute("SELECT 1 FROM payments WHERE charge_id=?", (charge,)).fetchone(): return
        c.execute("INSERT INTO users(user_id,username) VALUES(?,?) ON CONFLICT(user_id) DO NOTHING",
                  (uid, m.from_user.username or ""))
        row = c.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
        c.execute("UPDATE users SET balance=? WHERE user_id=?", (str(Decimal(row["balance"])+STAR_CREDIT), uid))
        c.execute("INSERT INTO payments(charge_id,user_id,stars,credit) VALUES(?,?,?,?)",
                  (charge, uid, STAR_PRICE, str(STAR_CREDIT)))
    await m.answer("✦ تم الدفع بنجاح ✦\n⭐ استلمنا 70 Telegram Stars.\n💎 أضفنا 0.5 نقطة إلى رصيدك.")

@dp.callback_query(F.data == "history")
async def history(call: CallbackQuery):
    with db() as c:
        rows = c.execute("SELECT stars,credit,created_at FROM payments WHERE user_id=? ORDER BY created_at DESC LIMIT 5",
                         (call.from_user.id,)).fetchall()
    if not rows: text = "📜 لا توجد عمليات شحن حتى الآن."
    else:
        text = "📜 آخر عمليات الشحن:\n" + "\n".join(
            f"⭐ {r['stars']} نجمة ← {fmt(r['credit'])} نقطة ({r['created_at']})" for r in rows)
    await call.message.edit_text(text, reply_markup=menu()); await call.answer()

@dp.callback_query(F.data == "support")
async def support(call: CallbackQuery):
    user = os.getenv("SUPPORT_USERNAME", "hway97ab").lstrip("@")
    await call.message.edit_text(f"🆘 للدعم والاستفسار: @{user}", reply_markup=menu())
    await call.answer()

@dp.message(Command("admin"))
async def admin(m: Message):
    if not is_admin(m.from_user.id):
        await m.answer("غير مسموح."); return
    with db() as c:
        n = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        total = c.execute("SELECT COALESCE(SUM(CAST(balance AS REAL)),0) n FROM users").fetchone()["n"]
        paid = c.execute("SELECT COUNT(*) n FROM payments").fetchone()["n"]
    await m.answer(f"👑 لوحة الإدارة\n👥 المستخدمون: {n}\n💰 مجموع الأرصدة: {total:.3f}\n⭐ عمليات الشحن: {paid}")

async def health(request):
    return web.Response(text="YASINE STORE bot is running")

async def on_startup(app):
    init_db()
    url = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not url: raise RuntimeError("RENDER_EXTERNAL_URL is missing")
    await bot.set_webhook(url + WEBHOOK_PATH, secret_token=WEBHOOK_SECRET)

async def on_shutdown(app):
    await bot.delete_webhook()
    await bot.session.close()

def main():
    app = web.Application()
    app.router.add_get("/", health)
    app.on_startup.append(on_startup)
    app.on_shutdown.append(on_shutdown)
    SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=WEBHOOK_SECRET).register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)
    web.run_app(app, host="0.0.0.0", port=int(os.getenv("PORT", "10000")))

if __name__ == "__main__":
    main()
