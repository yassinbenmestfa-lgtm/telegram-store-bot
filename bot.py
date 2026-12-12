import os
import sqlite3
import logging
from decimal import Decimal
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

logging.basicConfig(level=logging.INFO)
TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "hway97ab").lstrip("@").lower()
DB_PATH = os.getenv("DB_PATH", "store.db")
REFERRAL_REWARD = Decimal("0.005")
STAR_PRICE = 70
STAR_CREDIT = Decimal("0.5")

if not TOKEN:
    raise RuntimeError("Set BOT_TOKEN in Render Environment Variables")

bot = Bot(TOKEN)
dp = Dispatcher()

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY, username TEXT, balance TEXT NOT NULL DEFAULT '0',
            referred_by INTEGER, referrals INTEGER NOT NULL DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS payments(
            charge_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, stars INTEGER NOT NULL,
            credit TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")

def money(v):
    return f"{Decimal(v):.3f}".rstrip("0").rstrip(".")

def get_user(uid):
    with db() as c:
        return c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()

def main_keyboard():
    k = InlineKeyboardBuilder()
    k.button(text="🛍 المنتجات", callback_data="products")
    k.button(text="💰 رصيدي", callback_data="balance")
    k.button(text="⭐ شحن الرصيد", callback_data="topup")
    k.button(text="🎁 رابط الإحالة", callback_data="referral")
    k.adjust(2, 2)
    return k.as_markup()

@dp.message(CommandStart())
async def start(message: Message):
    uid = message.from_user.id
    username = message.from_user.username or ""
    parts = (message.text or "").split(maxsplit=1)
    referrer = None
    if len(parts) == 2 and parts[1].startswith("ref"):
        try:
            referrer = int(parts[1][3:])
        except ValueError:
            pass
    with db() as c:
        exists = c.execute("SELECT user_id FROM users WHERE user_id=?", (uid,)).fetchone()
        if not exists:
            valid_ref = referrer if referrer and referrer != uid and c.execute(
                "SELECT user_id FROM users WHERE user_id=?", (referrer,)).fetchone() else None
            c.execute("INSERT INTO users(user_id, username, referred_by) VALUES(?,?,?)",
                      (uid, username, valid_ref))
            if valid_ref:
                old = c.execute("SELECT balance FROM users WHERE user_id=?", (valid_ref,)).fetchone()
                new_balance = Decimal(old["balance"]) + REFERRAL_REWARD
                c.execute("UPDATE users SET balance=?, referrals=referrals+1 WHERE user_id=?",
                          (str(new_balance), valid_ref))
    await message.answer(
        "أهلاً بك في المتجر الرقمي! 🛍\n"
        "نوفر منتجات رقمية وخدمات مشروعة فقط. اختر من القائمة:",
        reply_markup=main_keyboard())

@dp.callback_query(F.data == "balance")
async def balance(call: CallbackQuery):
    u = get_user(call.from_user.id)
    await call.message.edit_text(
        f"💰 رصيدك: {money(u['balance'] if u else '0')} نقطة\n"
        f"🎁 إحالاتك: {u['referrals'] if u else 0}",
        reply_markup=main_keyboard())
    await call.answer()

@dp.callback_query(F.data == "referral")
async def referral(call: CallbackQuery):
    me = await bot.get_me()
    u = get_user(call.from_user.id)
    link = f"https://t.me/{me.username}?start=ref{call.from_user.id}"
    await call.message.edit_text(
        f"🎁 رابط الإحالة الخاص بك:\n{link}\n\n"
        f"المكافأة: {money(REFERRAL_REWARD)} نقطة لكل مستخدم جديد ينضم عبر رابطك.\n"
        f"عدد إحالاتك: {u['referrals'] if u else 0}",
        reply_markup=main_keyboard(), disable_web_page_preview=True)
    await call.answer()

@dp.callback_query(F.data == "topup")
async def topup(call: CallbackQuery):
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title="شحن رصيد المتجر",
        description="إضافة 0.5 نقطة إلى رصيدك",
        payload=f"store-topup-{call.from_user.id}-70",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label="70 Telegram Stars", amount=STAR_PRICE)])
    await call.answer()

@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    expected = f"store-topup-{query.from_user.id}-70"
    if query.invoice_payload == expected and query.currency == "XTR" and query.total_amount == STAR_PRICE:
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="تعذر التحقق من عملية الدفع.")

@dp.message(F.successful_payment)
async def successful_payment(message: Message):
    payment = message.successful_payment
    uid = message.from_user.id
    charge = payment.telegram_payment_charge_id
    if payment.currency != "XTR" or payment.total_amount != STAR_PRICE:
        return
    with db() as c:
        already = c.execute("SELECT charge_id FROM payments WHERE charge_id=?", (charge,)).fetchone()
        if already:
            return
        c.execute("INSERT INTO users(user_id, username) VALUES(?,?) ON CONFLICT(user_id) DO NOTHING",
                  (uid, message.from_user.username or ""))
        u = c.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
        new_balance = Decimal(u["balance"]) + STAR_CREDIT
        c.execute("UPDATE users SET balance=? WHERE user_id=?", (str(new_balance), uid))
        c.execute("INSERT INTO payments(charge_id,user_id,stars,credit) VALUES(?,?,?,?)",
                  (charge, uid, STAR_PRICE, str(STAR_CREDIT)))
    await message.answer("✅ تم تأكيد الدفع وإضافة 0.5 نقطة إلى رصيدك.")

@dp.callback_query(F.data == "products")
async def products(call: CallbackQuery):
    await call.message.edit_text(
        "🛍 المنتجات الرقمية\n\n"
        "قائمة المنتجات فارغة حالياً. يمكن للأدمن إضافة منتجات رقمية مشروعة "
        "مثل قوالب التصميم أو الملفات التعليمية.\n\n"
        "لا يدعم المتجر بيع الحسابات المزيفة أو أرقام السبام أو خدمات الاحتيال.",
        reply_markup=main_keyboard())
    await call.answer()

@dp.message(Command("admin"))
async def admin(message: Message):
    username = (message.from_user.username or "").lower()
    if username != ADMIN_USERNAME:
        await message.answer("غير مسموح.")
        return
    with db() as c:
        users = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        total = c.execute("SELECT COALESCE(SUM(CAST(balance AS REAL)),0) n FROM users").fetchone()["n"]
    await message.answer(
        f"👑 لوحة الأدمن\nالمستخدمون: {users}\nإجمالي الأرصدة: {total:.3f}\n"
        "إعداد الأدمن الحالي: @" + ADMIN_USERNAME)

async def main():
    init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
