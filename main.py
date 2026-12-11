import os
import time
import threading
from flask import Flask, jsonify
import sqlite3
import telebot
from telebot import types

token = os.getenv("BOT_TOKEN", "").strip()
if not token and os.path.exists("token.txt"):
    token = open("token.txt").read().strip()

if not token:
    raise RuntimeError("BOT_TOKEN topilmadi! Render Environment Variables ga kiriting.")

bot = telebot.TeleBot(token, threaded=False)
me = bot.get_me().username

db_path = os.getenv("DATABASE_PATH", "anon.db")
db = sqlite3.connect(db_path, isolation_level=None, check_same_thread=False)

db.executescript("""
CREATE TABLE IF NOT EXISTS target(user INT PRIMARY KEY, owner INT);
CREATE TABLE IF NOT EXISTS q(owner INT, msg INT, sender INT, PRIMARY KEY(owner,msg));
CREATE TABLE IF NOT EXISTS ban(owner INT, sender INT, PRIMARY KEY(owner,sender));
CREATE TABLE IF NOT EXISTS off(user INT PRIMARY KEY);
""")

last = {}

LINK = "🔗 Mening havolam"
STAT = "📊 Statistika"
SET = "⚙️ Sozlamalar"

def one(sql, *a):
    return db.execute(sql, a).fetchone()

def menu():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(LINK)
    kb.row(STAT, SET)
    return kb

def say(u, message):
    bot.send_message(u, message, reply_markup=menu())

def link(u):
    say(
        u,
        f"Sizning havolangiz:\n"
        f"https://t.me/{me}?start={u}\n\n"
        "Uni do'stlaringizga yuboring!"
    )

def stat(u):
    n = one("SELECT COUNT(*) FROM q WHERE owner=?", u)[0]
    b = one("SELECT COUNT(*) FROM ban WHERE owner=?", u)[0]
    say(u, f"📊 Kelgan savollar: {n}\n🚫 Bloklanganlar: {b}")

def pause(u, state):
    if state:
        db.execute("INSERT OR IGNORE INTO off VALUES(?)", (u,))
    else:
        db.execute("DELETE FROM off WHERE user=?", (u,))

    say(
        u,
        "⏸ Savol qabul qilish yopildi."
        if state else "▶️ Savol qabul qilish ochildi."
    )

def settings(u):
    closed = one("SELECT 1 FROM off WHERE user=?", u)
    status = "yopiq ⏸" if closed else "ochiq ✅"

    kb = types.InlineKeyboardMarkup()
    kb.row(
        types.InlineKeyboardButton("▶️ Ochish", callback_data="on"),
        types.InlineKeyboardButton("⏸ Yopish", callback_data="off")
    )

    bot.send_message(
        u,
        f"⚙️ Savol qabul qilish: {status}",
        reply_markup=kb
    )

HELP = """❓ Yordam

1. Havolangizni do'stlaringizga yuboring.
2. Savol kelganda unga reply qilib javob bering.

/stat — statistika
/off — savollarni yopish
/on — savollarni ochish
/start — bosh menyu"""

INFO = "ℹ️ Anonim savol boti. Ismingiz qabul qiluvchiga ko'rinmaydi."
ADMIN = "👤 Adminga murojaat: @czxreo"


@bot.message_handler(content_types=["text"])
def text_handler(m):
    u = m.from_user.id
    t = m.text.strip()
    p = t.split()
    cmd = p[0].split("@")[0].lower() if p else ""

    try:
        if cmd == "/start":
            if len(p) > 1 and p[1].isdigit():
                owner = int(p[1])

                if owner != u:
                    db.execute(
                        "REPLACE INTO target VALUES(?,?)",
                        (u, owner)
                    )
                    bot.send_message(
                        u,
                        "✍️ Anonim savolingizni yozing.\n"
                        "Bekor qilish: /start"
                    )
                    return

            db.execute("DELETE FROM target WHERE user=?", (u,))
            say(
                u,
                f"👋 Xush kelibsiz!\n\n"
                f"Sizning havolangiz:\n"
                f"https://t.me/{me}?start={u}\n\n"
                "Havolani do'stlaringizga yuboring."
            )
            return

        if cmd in ("/stat", "/stats") or t == STAT:
            stat(u)
            return

        if cmd == "/off":
            pause(u, True)
            return

        if cmd == "/on":
            pause(u, False)
            return

        if cmd == "/help":
            say(u, HELP)
            return

        if cmd == "/admin":
            kb = telebot.types.InlineKeyboardMarkup()
            kb.add(
                telebot.types.InlineKeyboardButton(
                    "✉️ Adminga yozish",
                    url="https://t.me/czxreo"
                )
            )
            bot.send_message(u, ADMIN, reply_markup=kb)
            return

        if cmd == "/info":
            say(u, INFO + "\n\n" + ADMIN)
            return

        if t == LINK:
            link(u)
            return

        if t == SET:
            settings(u)
            return

        if cmd.startswith("/"):
            say(u, "Noma'lum buyruq. /help ni bosing.")
            return

        # Javob berish
        if m.reply_to_message:
            r = one(
                "SELECT sender FROM q WHERE owner=? AND msg=?",
                u,
                m.reply_to_message.message_id
            )

            if r:
                bot.send_message(
                    r[0],
                    "💬 Savolingizga javob:\n\n" + t[:3500]
                )
                bot.reply_to(m, "Javob yuborildi ✅")
                return

        # Anonim savol yuborish
        target = one("SELECT owner FROM target WHERE user=?", u)

        if not target:
            say(u, "Havolangizni olish uchun /start bosing.")
            return

        owner = target[0]

        if one("SELECT 1 FROM off WHERE user=?", owner):
            db.execute("DELETE FROM target WHERE user=?", (u,))
            say(u, "⏸ Bu foydalanuvchi hozir savol qabul qilmayapti.")
            return

        if time.time() - last.get(u, 0) < 20:
            say(u, "⏳ Iltimos, 20 soniya kuting.")
            return

        if one(
            "SELECT 1 FROM ban WHERE owner=? AND sender=?",
            owner, u
        ):
            db.execute("DELETE FROM target WHERE user=?", (u,))
            say(u, "Savol yuborilmadi.")
            return

        kb = types.InlineKeyboardMarkup()
        kb.add(
            types.InlineKeyboardButton(
                "🚫 Bloklash",
                callback_data="ban"
            )
        )

        sent = bot.send_message(
            owner,
            "📩 Anonim savol:\n\n"
            + t[:3500]
            + "\n\n↩️ Javob uchun reply qiling.",
            reply_markup=kb
        )

        db.execute(
            "REPLACE INTO q VALUES(?,?,?)",
            (owner, sent.message_id, u)
        )

        last[u] = time.time()
        db.execute("DELETE FROM target WHERE user=?", (u,))
        say(u, "Savol yuborildi ✅")

    except telebot.apihelper.ApiTelegramException:
        try:
            bot.send_message(u, "Xatolik yuz berdi. Qayta urinib ko'ring.")
        except Exception:
            pass


@bot.callback_query_handler(func=lambda c: c.data in ("ban", "on", "off"))
def callbacks(c):
    u = c.from_user.id

    try:
        if c.data == "ban":
            r = one(
                "SELECT sender FROM q WHERE owner=? AND msg=?",
                u,
                c.message.message_id
            )

            if r:
                db.execute(
                    "INSERT OR IGNORE INTO ban VALUES(?,?)",
                    (u, r[0])
                )
                bot.answer_callback_query(c.id, "Bloklandi 🚫")
            else:
                bot.answer_callback_query(c.id, "Savol topilmadi.")

        elif c.data == "on":
            pause(u, False)
            bot.answer_callback_query(c.id, "Savollar ochildi ✅")

        elif c.data == "off":
            pause(u, True)
            bot.answer_callback_query(c.id, "Savollar yopildi ⏸")

    except telebot.apihelper.ApiTelegramException:
        bot.answer_callback_query(c.id, "Xatolik yuz berdi.")


app = Flask(__name__)

@app.route("/")
def home():
    return "ANONIM BOT SERVER IS RUNNING", 200

@app.route("/health")
def health():
    return jsonify(status="ok", bot=me), 200

def run_bot():
    print("Bot ishlayapti:", me)
    bot.infinity_polling(skip_pending=True)

threading.Thread(target=run_bot, daemon=True).start()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)))
