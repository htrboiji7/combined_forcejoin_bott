import os
import logging
from datetime import datetime, timedelta
from pymongo import MongoClient
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# ---------------- CONFIG (do NOT hardcode sensitive values; use env vars) -------------
BOT_TOKEN = os.getenv("BOT_TOKEN")   # set this in Render environment
MONGO_URI = os.getenv("MONGO_URI")   # set this in Render environment

# Channels: put usernames WITHOUT @ here (already confirmed)
REQUIRED_CHANNELS = [
    "Cric_Fantast07",
    "Htr_Edits",
    "Paisa_Looterss",
    "KaalBomber",
]

# ---------------- DB init ----------------
if not MONGO_URI:
    raise RuntimeError("MONGO_URI environment variable not set")

client = MongoClient(MONGO_URI)
db = client["telegram_bot"]
users = db["users"]

# ---------------- misc ----------------
logging.basicConfig(level=logging.INFO)
user_state = {}   # in-memory state for waiting number input (simple approach)

# ---------------- helpers ----------------
def get_user_doc(user_id: int):
    doc = users.find_one({"user_id": user_id})
    if not doc:
        doc = {
            "user_id": user_id,
            "points": 0,
            "referrals": 0,
            "last_bonus": None,    # stored as datetime
            "referred_by": None
        }
        users.insert_one(doc)
    return users.find_one({"user_id": user_id})

async def is_joined_all(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Return True if user is member of all REQUIRED_CHANNELS (best-effort)."""
    for ch in REQUIRED_CHANNELS:
        try:
            member = await context.bot.get_chat_member(f"@{ch}", user_id)
            # accepted statuses: "creator", "administrator", "member"
            if member.status in ("left", "kicked"):
                return False
        except Exception:
            # if any error (bot not admin or channel invalid), treat as not joined
            return False
    return True

# ---------------- /start ----------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id

    # handle referral param: if user started with /start <refid>
    # telegram /start may deliver args via context.args (if starting with ?start=...)
    if context.args:
        try:
            raw = context.args[0]
            # support both numeric or prefixed formats (e.g. "ref_123")
            if raw.startswith("ref_"):
                ref_id = int(raw.split("_", 1)[1])
            else:
                ref_id = int(raw)
            if ref_id != user_id:
                ref_doc = users.find_one({"user_id": ref_id})
                if ref_doc:
                    # credit 1 point for the referrer and increment referrals
                    users.update_one({"user_id": ref_id}, {"$inc": {"points": 1, "referrals": 1}})
                    # set referred_by for this user (only once)
                    users.update_one({"user_id": user_id}, {"$set": {"referred_by": ref_id}}, upsert=True)
        except Exception:
            pass

    # Ensure user exists in DB
    get_user_doc(user_id)

    # Force-join check
    joined = await is_joined_all(user_id, context)
    if not joined:
        # send join buttons + verify
        buttons = []
        for i, ch in enumerate(REQUIRED_CHANNELS, start=1):
            buttons.append([InlineKeyboardButton(f"Join Channel {i}", url=f"https://t.me/{ch}")])
        buttons.append([InlineKeyboardButton("I HAVE JOINED ✅", callback_data="verify")])
        await update.message.reply_text(
            "🛑𝗠𝘂𝘀𝘁 𝗝𝗼𝗶𝗻 𝗔𝗹𝗹 𝗖𝗵𝗮𝗻𝗻𝗲𝗹𝘀 𝗧𝗼 𝗦𝘁𝗮𝗿𝘁 𝗧𝗵𝗶𝘀 𝗕𝗼𝘁\n\n"
            "Join all channels using the buttons below, then press ✅ Verify.",
            reply_markup=InlineKeyboardMarkup(buttons)
        )
        return

    # If joined -> show main menu
    menu = [
        [InlineKeyboardButton("💣 Start Simulation", callback_data="bomb")],
        [InlineKeyboardButton("➕ Friends", callback_data="friends")],
        [InlineKeyboardButton("👤 Balance", callback_data="balance")],
        [InlineKeyboardButton("🔍 Buy Points", callback_data="buy")],
        [InlineKeyboardButton("🎁 Bonus", callback_data="bonus")],
        [InlineKeyboardButton("🚧 Disclaimer", callback_data="disc")],
    ]
    await update.message.reply_text("Free Sms & Call Bomber 💣 (Simulation Only)", reply_markup=InlineKeyboardMarkup(menu))

# ---------------- callback queries ----------------
async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    user = q.from_user
    uid = user.id

    # verify pressed after join
    if q.data == "verify":
        if await is_joined_all(uid, context):
            await start(q, context)   # reuse start to show menu
        else:
            await q.edit_message_text("❌ You still have not joined all the channels. Please join and press Verify again.")
        return

    # Bomb (simulation) flow
    if q.data == "bomb":
        user_state[uid] = "awaiting_number"
        await q.edit_message_text(
            "Welcome To Hanggg Bomber 🇮🇳\n\n⚠️ Note - Enter Only 10 Digit Number (No country code)\n\n📥 Enter Target Number →"
        )
        return

    # Friends / referral
    if q.data == "friends":
        doc = get_user_doc(uid)
        bot_username = (await context.bot.get_me()).username
        link = f"https://t.me/{bot_username}?start=ref_{uid}"
        await q.edit_message_text(
            f"🙌🏻 Total Refers = {doc.get('referrals', 0)} User(s)\n\n"
            f"🙌🏻 Your Invite Link = {link}\n\n🪢 Invite to Earn 1 Point Per Invite"
        )
        return

    # Balance
    if q.data == "balance":
        doc = get_user_doc(uid)
        await q.edit_message_text(
            f"🙌🏻 User = {user.first_name}\n💰 Balance = {doc.get('points', 0)} Point\n\n🪢 Invite To Earn More"
        )
        return

    # Buy points UI (just info)
    if q.data == "buy":
        await q.edit_message_text(
            "Minimum Point 100 Buy\nContact @Undefeatable_Vikash77\n\n"
            "100 point = ₹100\n250 point = ₹200\n500 point = ₹400\n\nOnly Serious Buyer Come Not Timepasser 🔥"
        )
        return

    # Bonus
    if q.data == "bonus":
        doc = get_user_doc(uid)
        last = doc.get("last_bonus")
        now = datetime.utcnow()
        if last and (now - last) < timedelta(hours=24):
            remaining = timedelta(hours=24) - (now - last)
            hrs = remaining.seconds // 3600
            mins = (remaining.seconds % 3600) // 60
            await q.edit_message_text(f"⛔ You have already received a bonus in the last 24 hours!\n▶️ Please come back after {hrs}h {mins}m")
            return
        # credit bonus
        users.update_one({"user_id": uid}, {"$inc": {"points": 2}, "$set": {"last_bonus": now}}, upsert=True)
        await q.edit_message_text("🎁 Congrats! You received 2 Point\n🔍 Check back after 24 hours!")
        return

    # Disclaimer
    if q.data == "disc":
        await q.edit_message_text(
            "🚨 महत्वपूर्ण सूचना - कृपया ध्यान दें 🚨\n\n"
            "यह बॉट केवल मनोरंजन (Fun) और मज़ाक (Prank) के उद्देश्य से बनाया गया है।\n"
            "⚠ किसी भी दुरुपयोग की जिम्मेदारी आपकी होगी।\n\nकृपया इस बॉट का उपयोग सुरक्षित और जिम्मेदारी से करें। 🙏"
        )
        return

# ---------------- message handler (number input) ----------------
async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text.strip()

    # handle awaiting number input
    if user_state.get(uid) == "awaiting_number":
        if not text.isdigit() or len(text) != 10:
            await update.message.reply_text("❌ Invalid number! Enter 10 digits only (no country code).")
            return
        # reset state
        user_state[uid] = None
        # simulate result and optionally award points for simulation (example: +1)
        users.update_one({"user_id": uid}, {"$inc": {"points": 1}}, upsert=True)

        await update.message.reply_text(f"💣 Bomb Started On {text}\n(Simulation Only — No messages/calls are sent)")
        # show simulated progress
        for p in ("10%", "35%", "60%", "90%", "100%"):
            await update.message.reply_text(f"💥 Simulating Attack... {p}")
        await update.message.reply_text("✔ Completed (Simulation Only — No real messages sent)")
        return

    # other messages: ignore or instruct user
    await update.message.reply_text("Use /start to open menu.")

# ---------------- main ----------------
async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable missing. Set BOT_TOKEN in Render/Env.")
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))

    await app.run_polling()

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())