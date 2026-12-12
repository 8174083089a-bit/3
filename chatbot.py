from pyrogram import Client, filters, idle
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from motor.motor_asyncio import AsyncIOMotorClient
from aiohttp import web
import asyncio
import string
import random
import time
import os
import re
from dotenv import load_dotenv

# ================= ENV VARIABLES LOAD =================
load_dotenv()

# ================= OWNER DETAILS =================
API_ID = int(os.environ.get("API_ID", 35237965))
API_HASH = os.environ.get("API_HASH")
BOT_TOKEN = os.environ.get("BOT_TOKEN")
OWNER_ID = int(os.environ.get("OWNER_ID", 5884320645))
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "KILLER_367")

# ================= MONGODB SETUP ====================
MONGO_URL = os.environ.get("MONGO_URI")
mongo_client = AsyncIOMotorClient(MONGO_URL)
db = mongo_client["MediaSaverPro_DB"]

media_col = db["media"]
users_col = db["users"]
settings_col = db["settings"]
chat_map_col = db["chat_map"]

# ================= PREMIUM & LIMIT SETTINGS =================
MAX_FREE_LINKS = 3
LIMIT_RESET_TIME = 86400  # 24 Hours

app = Client("MediaSaverBotPro", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

pending_groups = {}
ADMIN_STATE = {}

# ================= FONT GENERATOR =================
FONT_TABLE = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "ᴀʙᴄᴅᴇғɢʜɪᴊᴋʟᴍɴᴏᴘǫʀsᴛᴜᴠᴡxʏᴢ" * 2
)

def get_font(text):
    return text.translate(FONT_TABLE)

def format_gcast_text(text):
    if not text:
        return ""
    pattern = r'(https?://[^\s]+|www\.[^\s]+|@[A-Za-z0-9_]+)'
    parts = re.split(pattern, text)
    formatted_msg = ""
    for part in parts:
        if re.match(pattern, part):
            formatted_msg += part
        elif part.strip():
            formatted_msg += f"**{get_font(part)}**"
        else:
            formatted_msg += part
    return formatted_msg + " ✨"

def generate_unique_code():
    return ''.join(random.choices(string.ascii_letters + string.digits, k=8))

# ================= DATABASE HELPER FUNCTIONS =================
async def init_db():
    settings = await settings_col.find_one({"_id": "bot_settings"})
    if not settings:
        await settings_col.insert_one({
            "_id": "bot_settings",
            "custom_link": None,
            "backup_link": None,
            "qr_file_id": None,
            "plan_text": get_font("🥇 **PLAN 1:** 1 DAYS - **₹10**\n🥈 **PLAN 2:** 7 DAYS - **₹40**\n🥉 **PLAN 3:** 30 DAYS - **₹100**") + " ✨",
            "admins": []
        })
    elif "admins" not in settings:
        await settings_col.update_one({"_id": "bot_settings"}, {"$set": {"admins": []}})

async def get_settings():
    return await settings_col.find_one({"_id": "bot_settings"})

async def update_settings(key, value):
    await settings_col.update_one({"_id": "bot_settings"}, {"$set": {key: value}})

async def get_user(user_id):
    user = await users_col.find_one({"_id": user_id})
    if not user:
        user = {"_id": user_id, "usage_count": 0, "last_reset": time.time()}
        await users_col.insert_one(user)
    return user

# ================= FILTERS =================
async def admin_check(_, client, message):
    if not message.from_user:
        return False
    if message.from_user.id == OWNER_ID:
        return True
    settings = await get_settings()
    admins = settings.get("admins", []) if settings else []
    return message.from_user.id in admins

is_admin = filters.create(admin_check)

async def not_command_check(_, client, message):
    return not (message.text or "").startswith("/")

not_command = filters.create(not_command_check)

# ================= ADMIN DASHBOARD COMMANDS =================
@app.on_message(filters.private & filters.command("admin") & filters.user(OWNER_ID))
async def add_admin(client, message):
    cmd = message.text.split()
    if len(cmd) < 2:
        await message.reply_text(get_font("⚠️ **INVALID FORMAT!**\n**USAGE:** `/admin USER_ID`") + " ✨")
        return
    target_id = int(cmd[1]) if cmd[1].isdigit() else cmd[1]
    await settings_col.update_one({"_id": "bot_settings"}, {"$addToSet": {"admins": target_id}})
    await message.reply_text(get_font("✅ **USER HAS BEEN PROMOTED TO ADMIN.**") + " ✨")

@app.on_message(filters.private & filters.command("unadmin") & filters.user(OWNER_ID))
async def remove_admin(client, message):
    cmd = message.text.split()
    if len(cmd) < 2:
        await message.reply_text(get_font("⚠️ **INVALID FORMAT!**\n**USAGE:** `/unadmin USER_ID`") + " ✨")
        return
    target_id = int(cmd[1]) if cmd[1].isdigit() else cmd[1]
    await settings_col.update_one({"_id": "bot_settings"}, {"$pull": {"admins": target_id}})
    await message.reply_text(get_font("✅ **USER HAS BEEN DEMOTED FROM ADMIN.**") + " ✨")

@app.on_message(filters.private & filters.command("users") & is_admin)
async def show_all_users(client, message):
    total = await users_col.count_documents({})
    msg = get_font("📊 **BOT STATISTICS**\n\n**TOTAL USERS:** ") + str(total) + get_font("\n_(USERS WHO STARTED THE BOT)_") + " ✨"
    await message.reply_text(msg)

@app.on_message(filters.private & filters.command("premiumlist") & is_admin)
async def show_premium_list(client, message):
    cursor = users_col.find({"premium_expiry": {"$exists": True, "$ne": None}})
    premium_users = await cursor.to_list(length=None)
    if not premium_users:
        await message.reply_text(get_font("📂 **NO PREMIUM USERS FOUND.**") + " ✨")
        return
    text = get_font("💎 **PREMIUM USERS LIST:**\n\n")
    current_time = time.time()
    for i, user in enumerate(premium_users, 1):
        remaining_days = max(0, int((user["premium_expiry"] - current_time) / 86400))
        tier = "⭐ (SUPER)" if user.get("is_super") else "🔹 (NORMAL)"
        text += get_font(f"**{i}.** 👤 ") + user.get('premium_name', 'User') + get_font(" (ID: ") + f"`{user['_id']}`" + get_font(f") | {tier} | ⏳ **EXPIRES IN:** {remaining_days} DAYS\n")
    await message.reply_text(text + " ✨")

@app.on_message(filters.private & filters.command("gcast") & is_admin)
async def broadcast_message(client, message):
    is_reply = bool(message.reply_to_message)
    if not is_reply and len(message.command) < 2:
        await message.reply_text(get_font("⚠️ **INVALID FORMAT!**\n**USAGE:** `/gcast Hello everyone!`\nOR REPLY TO A PHOTO/MESSAGE WITH `/gcast`.") + " ✨")
        return

    wait_msg = await message.reply_text(get_font("⏳ **BROADCAST STARTING... PLEASE WAIT.**") + " ✨")
    success_count = 0
    failed_count = 0
    cmd_text = message.text.split(None, 1)[1] if len(message.command) > 1 else None

    async for user in users_col.find({}, {"_id": 1}):
        try:
            if is_reply:
                rep_msg = message.reply_to_message
                caption = cmd_text or rep_msg.caption or rep_msg.text or ""
                formatted = format_gcast_text(caption)
                if rep_msg.media:
                    await rep_msg.copy(user["_id"], caption=formatted)
                elif formatted:
                    await client.send_message(user["_id"], formatted)
                else:
                    await rep_msg.copy(user["_id"])
            else:
                await client.send_message(user["_id"], format_gcast_text(cmd_text))
            success_count += 1
            await asyncio.sleep(0.1)
        except Exception:
            failed_count += 1

    await wait_msg.edit_text(
        get_font("✅ **BROADCAST COMPLETE!**\n\n🟢 **SENT SUCCESSFULLY:** ") + str(success_count) +
        get_font("\n🔴 **FAILED/BLOCKED:** ") + str(failed_count) + " ✨"
    )

@app.on_message(filters.private & filters.command("link") & is_admin)
async def set_media_link(client, message):
    cmd = message.text.split(None, 1)
    if len(cmd) < 2:
        await message.reply_text(get_font("⚠️ **INVALID FORMAT!**\n**USAGE:** `/link https://example.com`\n_(TO DISABLE: `/link off`)_") + " ✨")
        return
    link = cmd[1].strip()
    if link.lower() == "off":
        await update_settings("custom_link", None)
        await message.reply_text(get_font("✅ **LINK BUTTON REMOVED!**\nTHE BUTTON WILL NO LONGER APPEAR BELOW THE MEDIA.") + " ✨")
    else:
        await update_settings("custom_link", link)
        await message.reply_text(get_font("✅ **LINK SET SUCCESSFULLY!**\nNOW A 'MORE' BUTTON WILL APPEAR UNDER ALL MEDIA REDIRECTING TO:\n") + f"{link} ✨")

@app.on_message(filters.private & filters.command("backup") & is_admin)
async def set_backup_link(client, message):
    cmd = message.text.split(None, 1)
    if len(cmd) < 2:
        await message.reply_text(get_font("⚠️ **INVALID FORMAT!**\n**USAGE:** `/backup https://example.com`\n_(TO DISABLE: `/backup off`)_") + " ✨")
        return
    link = cmd[1].strip()
    if link.lower() == "off":
        await update_settings("backup_link", None)
        await message.reply_text(get_font("✅ **BACKUP BUTTON REMOVED!**\nTHE BUTTON WILL NO LONGER APPEAR BELOW THE MEDIA.") + " ✨")
    else:
        await update_settings("backup_link", link)
        await message.reply_text(get_font("✅ **BACKUP LINK SET SUCCESSFULLY!**\nNOW A 'BACKUP' BUTTON WILL APPEAR UNDER ALL MEDIA REDIRECTING TO:\n") + f"{link} ✨")

async def grant_premium(client, message, is_super):
    command = "superapprove" if is_super else "approve"
    try:
        cmd = message.text.split()
        if len(cmd) < 3:
            await message.reply_text(get_font("⚠️ **INVALID FORMAT!**\n**USAGE:** ") + f"`/{command} USER_ID DAYS` ✨")
            return
        target_user = int(cmd[1]) if cmd[1].isdigit() else cmd[1]
        days = int(cmd[2])
        try:
            user = await client.get_users(target_user)
        except Exception:
            await message.reply_text(get_font("❌ **USER NOT FOUND.**") + " ✨")
            return

        await users_col.update_one(
            {"_id": user.id},
            {"$set": {"premium_expiry": time.time() + days * 86400, "premium_name": user.first_name, "is_super": is_super}},
            upsert=True
        )

        title = "SUPER PREMIUM" if is_super else "PREMIUM"
        access = "CAN SAVE & FORWARD MEDIA" if is_super else "CAN ONLY VIEW MEDIA"
        await message.reply_text(get_font(f"✅ **{title} APPROVED!**\n👤 **USER:** ") + user.first_name + get_font(" (ID: ") + f"`{user.id}`" + get_font(f")\n⏳ **DURATION:** {days} DAYS\n**ACCESS:** {access}") + " ✨")
        await client.send_message(user.id, get_font(f"🎉 **CONGRATULATIONS!**\n**THE ADMIN HAS GRANTED YOU {title} ACCESS FOR {days} DAYS!**") + " ✨")
    except Exception as e:
        await message.reply_text(get_font("❌ **ERROR:** ") + str(e) + " ✨")

@app.on_message(filters.private & filters.command("superapprove") & is_admin)
async def super_approve_premium(client, message):
    await grant_premium(client, message, True)

@app.on_message(filters.private & filters.command("approve") & is_admin)
async def approve_premium(client, message):
    await grant_premium(client, message, False)

@app.on_message(filters.private & filters.command("unapprove") & is_admin)
async def unapprove_premium(client, message):
    cmd = message.text.split()
    if len(cmd) < 2:
        await message.reply_text(get_font("⚠️ **INVALID FORMAT!**\n**USAGE:** `/unapprove USER_ID`") + " ✨")
        return
    target_user = int(cmd[1]) if cmd[1].isdigit() else cmd[1]
    res = await users_col.update_one({"_id": target_user}, {"$unset": {"premium_expiry": "", "premium_name": "", "is_super": ""}})
    if res.modified_count > 0:
        await message.reply_text(get_font("✅ **PREMIUM REMOVED SUCCESSFULLY FOR USER **") + f"`{target_user}`." + " ✨")
        try:
            await client.send_message(target_user, get_font("⚠️ **NOTICE:** **YOUR PREMIUM ACCESS HAS BEEN CANCELLED BY THE ADMIN.**") + " ✨")
        except Exception:
            pass
    else:
        await message.reply_text(get_font("❌ **THIS USER IS NOT IN THE PREMIUM LIST.**") + " ✨")

@app.on_message(filters.private & filters.command("refresh") & is_admin)
async def refresh_limits(client, message):
    wait_msg = await message.reply_text(get_font("⏳ **REFRESHING LIMITS FOR ALL FREE users... PLEASE WAIT.**") + " ✨")
    await users_col.update_many({}, {"$set": {"usage_count": 0, "last_reset": time.time()}})
    reset_count = 0
    async for user in users_col.find({"usage_count": 0}):
        try:
            await client.send_message(
                user["_id"],
                get_font(f"🎉 **GOOD NEWS! ADMIN HAS REFRESHED YOUR LIMITS!** 🎉\n\n**YOU CAN NOW OPEN {MAX_FREE_LINKS} MORE LINKS ABSOLUTELY FREE!**") + " ✨"
            )
            reset_count += 1
            await asyncio.sleep(0.1)
        except Exception:
            pass
    await wait_msg.edit_text(get_font("✅ **LIMITS REFRESHED SUCCESSFULLY!**\n\n**TOTAL USERS NOTIFIED:** ") + str(reset_count) + " ✨")

@app.on_message(filters.private & filters.command("dlmedia") & is_admin)
async def delete_media_cmd(client, message):
    cmd = message.text.split()
    if len(cmd) < 2:
        await message.reply_text(get_font("⚠️ **INVALID FORMAT!**\n**USAGE:** `/dlmedia <LINK OR CODE>`") + " ✨")
        return
    code = cmd[1].split("start=")[-1]
    res = await media_col.delete_one({"_id": code})
    if res.deleted_count > 0:
        await message.reply_text(get_font("✅ **MEDIA WITH CODE **") + f"`{code}`" + get_font("** HAS BEEN DELETED FROM THE DATABASE.**") + " ✨")
    else:
        await message.reply_text(get_font("❌ **MEDIA CODE NOT FOUND IN THE DATABASE.**") + " ✨")

@app.on_message(filters.private & filters.command("plan") & is_admin)
async def setup_plan(client, message):
    ADMIN_STATE[message.from_user.id] = "WAITING_FOR_PLAN"
    await message.reply_text(get_font("📝 **PLAN SETUP INITIATED!**\n**PLEASE TYPE AND SEND YOUR NEW PLAN DETAILS NOW.**\n_EXAMPLE:_\n1 DAYS = ₹10\n7 DAYS = ₹40") + " ✨")

@app.on_message(filters.private & filters.command("premium") & is_admin)
async def premium_setup(client, message):
    ADMIN_STATE[message.from_user.id] = "WAITING_FOR_QR"
    await message.reply_text(get_font("🛠 **PREMIUM QR SETUP!**\n**PLEASE UPLOAD YOUR PAYMENT QR CODE (PHOTO).**") + " ✨")

# ================= OWNER REPLY -> USER =================
@app.on_message(filters.private & filters.incoming & filters.user(OWNER_ID) & filters.reply & not_command, group=-1)
async def owner_to_user(client, message):
    data = await chat_map_col.find_one({"_id": message.reply_to_message_id})
    if not data:
        return  # normal owner message
    try:
        await message.copy(data["user_id"])
        await message.reply_text("✅ Reply bhej diya", quote=True)
    except Exception as e:
        await message.reply_text(f"❌ Reply nahi gaya: {e}", quote=True)
    message.stop_propagation()

@app.on_message(filters.private & filters.incoming & filters.text & is_admin & not_command)
async def admin_text_handler(client, message):
    user_id = message.from_user.id
    if ADMIN_STATE.get(user_id) == "WAITING_FOR_PLAN":
        await update_settings("plan_text", get_font(message.text) + " ✨")
        ADMIN_STATE[user_id] = None
        await message.reply_text(get_font("✅ **NEW PLAN UPDATED SUCCESSFULLY!**\n**USERS WILL NOW SEE THIS NEW PLAN.**") + " ✨")

# ================= USER MESSAGE -> OWNER =================
@app.on_message(filters.private & filters.incoming & ~filters.service & ~is_admin & not_command)
async def user_to_owner(client, message):
    user = message.from_user
    if not user or user.is_bot:
        return
    await get_user(user.id)
    try:
        copied = await message.copy(OWNER_ID)
        info = await client.send_message(
            OWNER_ID,
            f"👤 {user.first_name}\n🆔 `{user.id}`\n↩️ Reply karke jawab dein",
            reply_to_message_id=copied.id
        )
        for msg_id in (copied.id, info.id):
            await chat_map_col.update_one({"_id": msg_id}, {"$set": {"user_id": user.id}}, upsert=True)
    except Exception as e:
        print(f"Forward Error: {e}")

# ================= ADMIN MEDIA UPLOAD =================
async def process_media_group(client, message, group_id):
    await asyncio.sleep(3)
    if group_id in pending_groups:
        media_list = pending_groups.pop(group_id)
        unique_code = generate_unique_code()
        await media_col.insert_one({"_id": unique_code, "files": media_list})
        bot_info = await client.get_me()
        link = f"https://t.me/{bot_info.username}?start={unique_code}"
        await message.reply_text(get_font(f"✅ **ALBUM SAVED! ({len(media_list)} FILES)**\n🔗 **LINK:**\n") + f"`{link}` ✨", quote=True)

@app.on_message(filters.private & filters.incoming & is_admin & (filters.document | filters.video | filters.photo | filters.audio))
async def save_media(client, message):
    user_id = message.from_user.id
    if ADMIN_STATE.get(user_id) == "WAITING_FOR_QR" and message.photo:
        await update_settings("qr_file_id", message.photo.file_id)
        ADMIN_STATE[user_id] = None
        await message.reply_text(get_font("🎉 **QR CODE SAVED SUCCESSFULLY!**\n**PREMIUM SETUP IS COMPLETE.**") + " ✨")
        return

    if message.document: file_id, media_type = message.document.file_id, "document"
    elif message.video: file_id, media_type = message.video.file_id, "video"
    elif message.photo: file_id, media_type = message.photo.file_id, "photo"
    elif message.audio: file_id, media_type = message.audio.file_id, "audio"
    else: return

    media_data = {"file_id": file_id, "type": media_type}
    group_id = message.media_group_id
    if group_id:
        if group_id not in pending_groups:
            pending_groups[group_id] = [media_data]
            asyncio.create_task(process_media_group(client, message, group_id))
        else:
            pending_groups[group_id].append(media_data)
    else:
        unique_code = generate_unique_code()
        await media_col.insert_one({"_id": unique_code, "files": [media_data]})
        bot_info = await client.get_me()
        link = f"https://t.me/{bot_info.username}?start={unique_code}"
        await message.reply_text(get_font("✅ **SINGLE MEDIA SAVED!**\n🔗 **LINK:**\n") + f"`{link}` ✨", quote=True)

# ================= MEDIA SENDING & AUTO DELETE =================
async def auto_delete_and_notify(client, chat_id, message_ids, unique_code):
    await asyncio.sleep(1200)  # 20 minutes
    try:
        await client.delete_messages(chat_id=chat_id, message_ids=message_ids)
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(get_font("GET AGAIN") + " ✨", callback_data=f"get_again_{unique_code}")]
        ])
        await client.send_message(
            chat_id,
            get_font("⚠️ **YOUR FILES GOT DELETED. IF YOU WANT THEM AGAIN, THEN CLICK 'GET AGAIN'.**") + " ✨",
            reply_markup=keyboard
        )
    except Exception as e:
        print(f"Delete/Notify Error: {e}")

async def process_and_send_media(client, chat_id, user_id, unique_code, count_limit=True):
    media_data = await media_col.find_one({"_id": unique_code})
    if not media_data:
        await client.send_message(chat_id, get_font("❌ **THIS LINK IS INVALID, EXPIRED, OR HAS BEEN DELETED.**") + " ✨")
        return

    user = await get_user(user_id)
    is_premium = False
    current_time = time.time()

    if user.get("premium_expiry"):
        if current_time < user["premium_expiry"]:
            is_premium = True
        else:
            await users_col.update_one({"_id": user_id}, {"$unset": {"premium_expiry": "", "premium_name": "", "is_super": ""}})
            await client.send_message(user_id, get_font("⚠️ **PLAN EXPIRED: YOUR PREMIUM HAS ENDED.**") + " ✨")

    settings = await get_settings()
    is_user_admin = (user_id == OWNER_ID) or (user_id in settings.get("admins", []))

    if not is_user_admin and not is_premium and count_limit:
        if current_time - user.get("last_reset", 0) >= LIMIT_RESET_TIME:
            await users_col.update_one({"_id": user_id}, {"$set": {"usage_count": 0, "last_reset": current_time}})
            user["usage_count"] = 0
        if user.get("usage_count", 0) >= MAX_FREE_LINKS:
            keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(get_font("BUY PREMIUM NOW") + " ✨", callback_data="buy_premium")]])
            await client.send_message(
                chat_id,
                get_font("🚫 **FREE LIMIT REACHED!**\n\n**YOUR FREE LIMIT IS EXHAUSTED. IT WILL RESET AUTOMATICALLY IN 24 HOURS.**\n**BUY PREMIUM TO UNLOCK UNLIMITED ACCESS NOW.**") + " ✨",
                reply_markup=keyboard
            )
            return
        await users_col.update_one({"_id": user_id}, {"$inc": {"usage_count": 1}})
        user["usage_count"] = user.get("usage_count", 0) + 1

    media_list = media_data["files"]
    status_msg = ""
    is_super = user.get("is_super", False)

    if not is_user_admin:
        if is_premium and is_super:
            status_msg = get_font("\n💎 **_SUPER PREMIUM MEMBER_**")
        elif is_premium:
            status_msg = get_font("\n💎 **_PREMIUM MEMBER_**")
        elif count_limit:
            status_msg = get_font(f"\n💡 **_FREE LINKS LEFT: {MAX_FREE_LINKS - user['usage_count']}_**")
        else:
            status_msg = get_font("\n💡 **_FREE (GET AGAIN USED)_**")

    should_protect = not (is_user_admin or (is_premium and is_super))
    top_message = get_font(f"📂 **YOU ARE RECEIVING {len(media_list)} FILES!**\n⏳ **ADVICE:** ALL FILES WILL BE AUTO-DELETED IN 20 MINUTES.") + status_msg + " ✨"
    await client.send_message(chat_id, top_message, protect_content=should_protect)

    buttons_row = []
    if settings.get("custom_link"):
        buttons_row.append(InlineKeyboardButton(get_font("MORE") + " ✨", url=settings["custom_link"]))
    if settings.get("backup_link"):
        buttons_row.append(InlineKeyboardButton(get_font("BACKUP") + " ✨", url=settings["backup_link"]))
    reply_markup = InlineKeyboardMarkup([buttons_row]) if buttons_row else None

    senders = {
        "document": client.send_document,
        "video": client.send_video,
        "photo": client.send_photo,
        "audio": client.send_audio,
    }
    sent_message_ids = []
    try:
        for media in media_list:
            send = senders.get(media["type"])
            if not send:
                continue
            sent_msg = await send(chat_id, media["file_id"], caption="", reply_markup=reply_markup, protect_content=should_protect)
            if sent_msg:
                sent_message_ids.append(sent_msg.id)
            await asyncio.sleep(0.5)
    except Exception as e:
        await client.send_message(chat_id, get_font("❌ **ERROR SENDING MEDIA:** ") + str(e) + " ✨")

    if sent_message_ids:
        asyncio.create_task(auto_delete_and_notify(client, chat_id, sent_message_ids, unique_code))

# ================= USER COMMANDS & CALLBACKS =================
@app.on_message(filters.private & filters.incoming & filters.command("start"))
async def handle_start(client, message):
    await get_user(message.from_user.id)
    text = message.text.split()
    if len(text) == 1:
        await message.reply_text(get_font("👋 **HELLO! I AM A PREMIUM MEDIA BOT. PLEASE ACCESS ME THROUGH VALID LINKS.**") + " ✨")
        return
    await process_and_send_media(client, message.chat.id, message.from_user.id, text[1], count_limit=True)

@app.on_callback_query(filters.regex(r"^get_again_(.*)"))
async def handle_get_again(client, callback_query):
    unique_code = callback_query.matches[0].group(1)
    try:
        await callback_query.message.delete()
    except Exception:
        pass
    await process_and_send_media(client, callback_query.message.chat.id, callback_query.from_user.id, unique_code, count_limit=False)

@app.on_callback_query(filters.regex("^buy_premium$"))
async def show_premium_details(client, callback_query):
    await callback_query.answer()
    settings = await get_settings()
    if not settings.get("qr_file_id"):
        await callback_query.message.edit_text(get_font("🛠 **PLAN UPDATE IN PROGRESS!**\n**PLEASE MESSAGE THE ADMIN:** ") + f"@{ADMIN_USERNAME} ✨")
        return

    plan_text = get_font("💎 **PREMIUM SUBSCRIPTION PLANS** 💎\n\n") + settings['plan_text'] + get_font(
        "\n\n**👉 HOW TO BUY?**\n"
        "**1.** PAY THE AMOUNT OF YOUR DESIRED PLAN ON THE QR CODE ABOVE.\n"
        "**2.** TAKE A SCREENSHOT OF THE PAYMENT AND **SEND IT DIRECTLY TO THIS BOT** OR TO ADMIN "
    ) + f"@{ADMIN_USERNAME}\n" + get_font("**3.** THE ADMIN WILL VERIFY AND GRANT YOUR PREMIUM ACCESS.") + " ✨"

    await callback_query.message.delete()
    await client.send_photo(chat_id=callback_query.from_user.id, photo=settings["qr_file_id"], caption=plan_text)

# ================= DUMMY WEB SERVER =================
async def handle(request):
    return web.Response(text="Bot is running smoothly! ✨")

async def web_server():
    web_app = web.Application()
    web_app.router.add_get('/', handle)
    runner = web.AppRunner(web_app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    await web.TCPSite(runner, '0.0.0.0', port).start()
    print(f"Dummy Web Server started on port {port}")

# ================= BACKGROUND TASKS =================
async def daily_premium_check():
    while True:
        await asyncio.sleep(86400)
        current_time = time.time()
        async for user in users_col.find({"premium_expiry": {"$exists": True, "$ne": None}}):
            expiry = user["premium_expiry"]
            if current_time >= expiry:
                await users_col.update_one({"_id": user["_id"]}, {"$unset": {"premium_expiry": "", "premium_name": "", "is_super": ""}})
                text = get_font("⚠️ **PREMIUM EXPIRED!**\n**YOUR PREMIUM SUBSCRIPTION HAS ENDED.**")
            else:
                remaining_days = int((expiry - current_time) / 86400)
                if remaining_days <= 0:
                    continue
                text = get_font(f"🔔 **PREMIUM REMINDER:**\n**YOUR PREMIUM WILL EXPIRE IN {remaining_days} DAYS.**")
            try:
                await app.send_message(user["_id"], text + " ✨")
            except Exception:
                pass

async def free_limit_reset_check():
    while True:
        await asyncio.sleep(60)
        current_time = time.time()
        async for user in users_col.find({"usage_count": {"$gt": 0}}):
            if (current_time - user.get("last_reset", 0)) >= LIMIT_RESET_TIME:
                await users_col.update_one({"_id": user["_id"]}, {"$set": {"usage_count": 0, "last_reset": current_time}})
                try:
                    await app.send_message(
                        user["_id"],
                        get_font(f"🔔 **GOOD NEWS!**\n\n**YOUR FREE LIMIT HAS BEEN RESET! 🎉**\n**YOU CAN NOW ACCESS {MAX_FREE_LINKS} LINKS FOR FREE AGAIN!**") + " ✨"
                    )
                except Exception:
                    pass

# ================= STARTUP LOGIC =================
async def main():
    print("Connecting to MongoDB...")
    await init_db()
    await app.start()
    print("BOT IS STARTING (MONGODB & WEB SERVER ACTIVE)...")
    asyncio.create_task(daily_premium_check())
    asyncio.create_task(free_limit_reset_check())
    asyncio.create_task(web_server())
    await idle()
    await app.stop()

if __name__ == "__main__":
    app.run(main())
