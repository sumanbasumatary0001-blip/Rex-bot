"""
Telegram "Join To Unlock" Bot  —  Termux-ready single file
============================================================
Install (in Termux):
    pkg install python -y
    pip install python-telegram-bot --break-system-packages

Run:
    python3 bot.py

⚠️  SECURITY: rotate your bot token with @BotFather (/revoke) before deploying — the old one was
    shared in plaintext earlier in this chat.
--------------------------------------------------------------------------------------------------
"""

import json
import logging
import traceback
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from telegram import (
    Update,
    KeyboardButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MessageEntity,
    InputMediaPhoto,
    InputMediaVideo,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = 8566508682
ADMIN_ID = 8566508682

BASE_DIR = Path(__file__).resolve().parent
USERS_FILE = BASE_DIR / "users.json"
ADMINS_FILE = BASE_DIR / "admins.json"
LINKS_CONFIG_FILE = BASE_DIR / "links_config.json"

# Source chat/messages (OPTION A — needs bot to be a member/admin of the channel)
SOURCE_CHANNEL = "photo_for_bot09"
WELCOME_PHOTO_MSG_ID = 7  # Photo message ID
WELCOME_VIDEO_MSG_ID = 8  # Video message ID
WELCOME_VOICE_MSG_ID = 9  # Voice message ID

# OPTION B — fill these in using /getfileid, OR set from Admin Panel
PHOTO_FILE_ID = ""
VIDEO_FILE_ID = ""
VOICE_FILE_ID = ""

CONFIG_FILE = BASE_DIR / "config.json"

# Default links
DEFAULT_LINKS = {
    "get_key": "https://t.me/Bot_key_01/4",
    "channel_1": "https://t.me/+Ou6BHxiXhUoyY2Rl",
    "channel_2": "https://t.me/+Ou6BHxiXhUoyY2Rl",
    "channel_3": "https://t.me/+Ou6BHxiXhUoyY2Rl",
    "channel_4": "https://t.me/+Ou6BHxiXhUoyY2Rl",
    "channel_5": "https://t.me/+Ou6BHxiXhUoyY2Rl",
    "channel_6": "https://t.me/+Ou6BHxiXhUoyY2Rl",
    "channel_7": "https://t.me/+Ou6BHxiXhUoyY2Rl",
    "check_joined": "https://t.me/+Ou6BHxiXhUoyY2Rl",
}

DEFAULT_SLOTS = [
    {"key": f"channel_{i}", "name": f"Channel {i}", "url": DEFAULT_LINKS[f"channel_{i}"]}
    for i in range(1, 8)
]

SLOTS_CONFIG_FILE = BASE_DIR / "slots_config.json"
VOICE_CONFIG_FILE = BASE_DIR / "voice_config.json"

EMOJI = {
    "yellow_circle": "6010495964098337416",
    "waving_hand": "5810003115444806550",
    "level_slider": "5809869086695366216",
    "computer": "5282843764451195532",
    "pointing_right": "6136201028262958848",
    "link": "5271604874419647061",
    "sheild": "6136694640264354066",
    "arrow": "6235417186572178718",
    "right": "6206521883555273721",
    "warning": "5420323339723881652",
    "join_channel": "6093386410549581063",
    "check_joined": "6080263490163973583",
}

# ---------------------------------------------------------------------------
# LINKS MANAGEMENT
# ---------------------------------------------------------------------------
def load_links():
    if LINKS_CONFIG_FILE.exists():
        try:
            data = json.loads(LINKS_CONFIG_FILE.read_text())
            # Ensure all default keys exist
            for key, value in DEFAULT_LINKS.items():
                if key not in data:
                    data[key] = value
            # One-time migration: the old default GET KEY URL is replaced by
            # the requested fixed starting URL, while future admin edits remain persistent.
            if data.get("get_key") == "https://t.me/LUFFY_HACKER":
                data["get_key"] = DEFAULT_LINKS["get_key"]
                save_links(data)
            return data
        except Exception:
            logger.warning("Failed to read links config, using defaults")
    return DEFAULT_LINKS.copy()

def save_links(links):
    LINKS_CONFIG_FILE.write_text(json.dumps(links, indent=2))

def get_link(key):
    links = load_links()
    return links.get(key, DEFAULT_LINKS.get(key, ""))

def update_link(key, new_url):
    links = load_links()
    links[key] = new_url
    save_links(links)


def load_slots():
    if SLOTS_CONFIG_FILE.exists():
        try:
            data = json.loads(SLOTS_CONFIG_FILE.read_text())
            if isinstance(data, list) and data:
                return [
                    {
                        "key": str(x.get("key")),
                        "name": str(x.get("name") or x.get("key")),
                        "url": str(x.get("url") or get_link(str(x.get("key")))),
                    }
                    for x in data if isinstance(x, dict) and x.get("key")
                ]
        except Exception:
            logger.warning("Failed to read slots config, using defaults")
    return [dict(x) for x in DEFAULT_SLOTS]

def save_slots(slots):
    SLOTS_CONFIG_FILE.write_text(json.dumps(slots, indent=2, ensure_ascii=False))
    links = load_links()
    for slot in slots:
        links[slot["key"]] = slot["url"]
    save_links(links)

def sync_slots():
    slots = load_slots()
    links = load_links()
    changed = False
    for slot in slots:
        if links.get(slot["key"]) and links[slot["key"]] != slot["url"]:
            slot["url"] = links[slot["key"]]
            changed = True
    if changed:
        save_slots(slots)
    return slots

def load_voice_config():
    return _load(VOICE_CONFIG_FILE, {
        "caption_enabled": True,
        "caption_text": "𝐕𝐨𝐢𝐜𝐞 𝐌𝐞𝐬𝐬𝐚𝐠𝐞",
    })

def save_voice_config(cfg):
    _save(VOICE_CONFIG_FILE, cfg)

# ---------------------------------------------------------------------------
# BOT API 9.4 — BUTTON STYLE + ICON SUPPORT
# ---------------------------------------------------------------------------
class _StyledKB(KeyboardButton):
    def __init__(self, text, style=None, icon_custom_emoji_id=None, **kwargs):
        super().__init__(text, **kwargs)
        self.__style = style
        self.__icon = icon_custom_emoji_id

    def to_dict(self, *args, **kwargs):
        d = super().to_dict(*args, **kwargs)
        if self.__style:
            d["style"] = self.__style
        if self.__icon:
            d["icon_custom_emoji_id"] = self.__icon
        return d

class _StyledIKB(InlineKeyboardButton):
    def __init__(self, text, style=None, icon_custom_emoji_id=None, **kwargs):
        super().__init__(text, **kwargs)
        self.__style = "success" if style == "active" else style
        self.__icon = icon_custom_emoji_id

    def to_dict(self, *args, **kwargs):
        d = super().to_dict(*args, **kwargs)
        if self.__style:
            d["style"] = self.__style
        if self.__icon:
            d["icon_custom_emoji_id"] = self.__icon
        return d

def _KB(text, style=None, icon_custom_emoji_id=None, **kwargs):
    if style == "active":
        style = "success"
    try:
        return _StyledKB(text, style=style, icon_custom_emoji_id=icon_custom_emoji_id, **kwargs)
    except Exception:
        try:
            return KeyboardButton(text, **kwargs)
        except Exception:
            return KeyboardButton(text)

def _IKB(text, style=None, icon_custom_emoji_id=None, **kwargs):
    try:
        return _StyledIKB(text, style=style, icon_custom_emoji_id=icon_custom_emoji_id, **kwargs)
    except Exception:
        try:
            return InlineKeyboardButton(text, **kwargs)
        except Exception:
            if "url" in kwargs:
                try:
                    return InlineKeyboardButton(text, url=kwargs["url"])
                except Exception:
                    pass
            return InlineKeyboardButton(text, callback_data=kwargs.get("callback_data", "noop"))

# ---------------------------------------------------------------------------
# PERSISTENCE
# ---------------------------------------------------------------------------
def _load(path: Path, default):
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            logger.warning("Failed to read %s, using default", path)
    return default

def _save(path: Path, data):
    path.write_text(json.dumps(data, indent=2))

def load_users():
    return set(_load(USERS_FILE, []))

def save_users(users):
    _save(USERS_FILE, sorted(users))

def load_admins():
    return set(_load(ADMINS_FILE, [OWNER_ID, ADMIN_ID]))

def save_admins(admins):
    _save(ADMINS_FILE, sorted(admins))

def is_admin(user_id: int) -> bool:
    return user_id in load_admins()

def load_config():
    return _load(CONFIG_FILE, {
        "photo_file_id": PHOTO_FILE_ID, 
        "video_file_id": VIDEO_FILE_ID, 
        "voice_file_id": VOICE_FILE_ID,
        "use_photo": True  # True = photo, False = video
    })

def save_config(cfg):
    _save(CONFIG_FILE, cfg)

RUNTIME = load_config()

# ---------------------------------------------------------------------------
# RICH TEXT BUILDER
# ---------------------------------------------------------------------------
def _utf16_len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2

def build_welcome_message(first_name: str):
    parts = []

    def add_text(t):
        parts.append({"text": t})

    def add_emoji(char, cid):
        parts.append({"text": char, "emoji": cid})

    def add_link(t, url):
        parts.append({"text": t, "link": url})

    add_emoji("🟡", EMOJI["yellow_circle"])
    add_text(f" 𝗪𝗘𝗟𝗖𝗢𝗠𝗘 𝗧𝗢 𝗩𝗔𝗟𝗜 𝗠𝗢𝗗𝗦 𝗙𝗥𝗘𝗘 𝗞𝗘𝗬 𝗧𝗥𝗔𝗜𝗟𝗦 {first_name}")
    add_emoji("👋", EMOJI["waving_hand"])
    add_text("\n\n")
    add_emoji("🎚", EMOJI["level_slider"])
    add_text(" 𝗕𝗘𝗟𝗢𝗪 𝗜𝗦 𝗔 𝗧𝗔𝗦𝗞 𝗚𝗜𝗩𝗘𝗡, 𝗖𝗢𝗠𝗣𝗟𝗘𝗧𝗘 𝗧𝗛𝗘𝗠 𝗔𝗡𝗗 𝗖𝗟𝗔𝗜𝗠 𝗙𝗥𝗘𝗘 𝗞𝗘𝗬 ")
    add_emoji("🖥", EMOJI["computer"])
    add_text("\n\n")
    add_emoji("👉", EMOJI["pointing_right"])
    add_text(" 𝗛𝗢𝗪 𝗧𝗢 𝗚𝗘𝗥𝗡𝗔𝗧𝗘 𝗞𝗘𝗬 ")
    add_emoji("🛡", EMOJI["sheild"])
    add_text("\n")
    add_emoji("➡️", EMOJI["arrow"])
    add_text(" ")
    add_link("𝐂𝐋𝐈𝐂𝐊 𝐇𝐄𝐑𝐄", get_link("get_key"))
    add_emoji("✅", EMOJI["right"])

    text = ""
    entities = []
    offset = 0
    for p in parts:
        t = p["text"]
        length = _utf16_len(t)
        if p.get("emoji"):
            entities.append(
                MessageEntity(
                    type=MessageEntity.CUSTOM_EMOJI,
                    offset=offset,
                    length=length,
                    custom_emoji_id=p["emoji"],
                )
            )
        elif p.get("link"):
            entities.append(
                MessageEntity(
                    type=MessageEntity.TEXT_LINK,
                    offset=offset,
                    length=length,
                    url=p["link"],
                )
            )
        text += t
        offset += length
    return text, entities

def build_voice_caption():
    """Build the editable voice caption using premium custom emojis."""
    cfg = load_voice_config()
    if not cfg.get("caption_enabled", True):
        return "", []

    parts = []
    def add_text(t): parts.append({"text": t})
    def add_emoji(char, cid): parts.append({"text": char, "emoji": cid})

    add_emoji("⚠️", EMOJI["warning"])
    add_text(" " + str(cfg.get("caption_text", "𝐈𝐌𝐏𝐎𝐑𝐓𝐀𝐍𝐓")) + " ")
    add_emoji("⚠️", EMOJI["warning"])

    text, entities, offset = "", [], 0
    for part in parts:
        t = part["text"]
        length = _utf16_len(t)
        if part.get("emoji"):
            entities.append(MessageEntity(
                type=MessageEntity.CUSTOM_EMOJI,
                offset=offset,
                length=length,
                custom_emoji_id=part["emoji"],
            ))
        text += t
        offset += length
    return text, entities


def slot_display_name(name: str) -> str:
    """Convert letters/digits in slot names to Mathematical Bold Unicode.
    Keeps spaces, emoji, punctuation, and other characters unchanged.
    """
    out = []
    for ch in str(name):
        code = ord(ch)
        if "A" <= ch <= "Z":
            out.append(chr(0x1D400 + code - ord("A")))
        elif "a" <= ch <= "z":
            out.append(chr(0x1D41A + code - ord("a")))
        elif "0" <= ch <= "9":
            # Mathematical bold digits are not contiguous with the letters.
            bold_digits = "𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗"
            out.append(bold_digits[code - ord("0")])
        else:
            out.append(ch)
    return "".join(out)


def build_channels_keyboard():
    """Channel buttons use premium custom emoji icons only."""
    rows = []
    slots = sync_slots()
    for i in range(0, len(slots), 2):
        rows.append([
            _IKB(
                slot_display_name(slot["name"]),
                style="primary",
                icon_custom_emoji_id=EMOJI["join_channel"],
                url=slot["url"],
            )
            for slot in slots[i:i + 2]
        ])

    # Direct URL button. No extra "required channels" message is generated.
    rows.append([
        _IKB(
            "𝐂𝐡𝐞𝐜𝐤 𝐉𝐨𝐢𝐧𝐞𝐝",
            style="success",
            icon_custom_emoji_id=EMOJI["check_joined"],
            url=get_link("check_joined"),
        )
    ])
    return InlineKeyboardMarkup(rows)


def build_admin_keyboard():
    return InlineKeyboardMarkup([
        [_IKB("📢 Broadcast", style="primary", callback_data="adm_broadcast"),
         _IKB("👥 Total User", style="primary", callback_data="adm_total_users")],
        [_IKB("➕ Add Admin", style="success", callback_data="adm_add_admin"),
         _IKB("➖ Remove Admin", style="danger", callback_data="adm_remove_admin")],
        [_IKB("🖼️ Set Photo", style="primary", callback_data="adm_set_photo"),
         _IKB("🎬 Set Video", style="primary", callback_data="adm_set_video")],
        [_IKB("🎙️ Voice", style="primary", callback_data="adm_voice"),
         _IKB("📦 Slots", style="primary", callback_data="adm_slots")],
        [_IKB("🔗 Set channel Links", style="primary", callback_data="adm_channel_links")],
        [_IKB("🔗 Get Key Link", style="primary", callback_data="adm_get_key"),
         _IKB("🔗 Check Join Link", style="primary", callback_data="adm_check_join")],
        [_IKB("📸 Use Photo", style="success", callback_data="adm_use_photo"),
         _IKB("🎥 Use Video", style="danger", callback_data="adm_use_video")],
    ])

def build_slots_keyboard():
    rows = []
    rows.append([_IKB("✏️ Edit Slot Name", style="primary", callback_data="slot_name_edit")])
    for slot in sync_slots():
        rows.append([
            _IKB(f"📦 {slot['name']}", callback_data=f"slot_edit_{slot['key']}"),
            _IKB("🗑️ Remove", callback_data=f"slot_remove_{slot['key']}"),
        ])
    rows.append([_IKB("➕ Add Slot", style="success", callback_data="slot_add")])
    rows.append([_IKB("🔙 Back", callback_data="adm_back")])
    return InlineKeyboardMarkup(rows)

def build_slot_name_keyboard():
    rows = []
    for slot in sync_slots():
        rows.append([_IKB(
            f"📦 Slot {slot['key'].replace('channel_', '')} — {slot['name']}",
            callback_data=f"slot_name_select_{slot['key']}"
        )])
    rows.append([_IKB("🔙 Back", callback_data="adm_slots")])
    return InlineKeyboardMarkup(rows)

def build_voice_keyboard():
    cfg = load_voice_config()
    status = "ON" if cfg.get("caption_enabled", True) else "OFF"
    return InlineKeyboardMarkup([
        [_IKB("🎙️ Set Voice", style="primary", callback_data="adm_set_voice"),
         _IKB("🗑️ Remove Voice", style="danger", callback_data="adm_remove_voice")],
        [_IKB("✏️ Edit Voice Text", style="primary", callback_data="adm_edit_voice_text"),
         _IKB(f"Caption: {status}", callback_data="adm_toggle_voice_caption")],
        [_IKB("🔙 Back", callback_data="adm_back")],
    ])

def build_channel_links_keyboard():
    """Show every current channel slot with Set Link and Remove actions."""
    rows = []
    for slot in sync_slots():
        rows.append([
            _IKB(
                f"📺 {slot['name']}",
                callback_data=f"adm_channel_link_info_{slot['key']}",
            ),
            _IKB(
                "🔗 Set Link",
                style="primary",
                callback_data=f"adm_channel_link_set_{slot['key']}",
            ),
            _IKB(
                "🗑️ Remove",
                style="danger",
                callback_data=f"adm_channel_link_remove_{slot['key']}",
            ),
        ])
    rows.append([_IKB("🔙 Back", callback_data="adm_back")])
    return InlineKeyboardMarkup(rows)


def build_link_settings_keyboard():
    return InlineKeyboardMarkup([
        [_IKB("🔗 Edit GET KEY", callback_data="adm_get_key"),
         _IKB("🔗 Edit Check Joined", callback_data="adm_check_join")],
        [_IKB("🔙 Back", callback_data="adm_back")],
    ])

def build_edit_links_keyboard():
    return build_link_settings_keyboard()

# ---------------------------------------------------------------------------
# HANDLERS
# ---------------------------------------------------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat_id = update.effective_chat.id

    users = load_users()
    if user.id not in users:
        users.add(user.id)
        save_users(users)

    # Build welcome text and keyboard
    text, entities = build_welcome_message(user.first_name or "there")
    keyboard = build_channels_keyboard()
    
    # Send PHOTO or VIDEO with caption + buttons (main media message)
    try:
        if RUNTIME.get("use_photo", True):
            # Send PHOTO with caption + buttons
            if RUNTIME.get("photo_file_id"):
                await context.bot.send_photo(
                    chat_id=chat_id,
                    photo=RUNTIME["photo_file_id"],
                    caption=text,
                    caption_entities=entities,
                    reply_markup=keyboard
                )
            else:
                # Fallback to source channel
                try:
                    await context.bot.copy_message(
                        chat_id=chat_id,
                        from_chat_id=f"@{SOURCE_CHANNEL}",
                        message_id=WELCOME_PHOTO_MSG_ID,
                    )
                except Exception:
                    # Only send the welcome text separately if the source photo
                    # could not be copied.
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=text,
                        entities=entities,
                        reply_markup=keyboard,
                    )
        else:
            # Send VIDEO with caption + buttons
            if RUNTIME.get("video_file_id"):
                await context.bot.send_video(
                    chat_id=chat_id,
                    video=RUNTIME["video_file_id"],
                    caption=text,
                    caption_entities=entities,
                    reply_markup=keyboard
                )
            else:
                # Fallback to source channel
                try:
                    await context.bot.copy_message(
                        chat_id=chat_id,
                        from_chat_id=f"@{SOURCE_CHANNEL}",
                        message_id=WELCOME_VIDEO_MSG_ID,
                    )
                except Exception:
                    # Only send the welcome text separately if the source video
                    # could not be copied.
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=text,
                        entities=entities,
                        reply_markup=keyboard,
                    )
    except Exception as e:
        logger.error("Could not send media with caption:\n%s", traceback.format_exc())
        # Fallback: send text separately
        await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            entities=entities,
            reply_markup=keyboard,
        )

    # Send VOICE separately (with its own caption)
    try:
        if RUNTIME.get("voice_file_id"):
            caption_text, caption_entities = build_voice_caption()
            await context.bot.send_voice(
                chat_id=chat_id,
                voice=RUNTIME["voice_file_id"],
                caption=caption_text,
                caption_entities=caption_entities
            )
        else:
            logger.info(
                "No VOICE_FILE_ID configured; skipping welcome voice. "
                "Set a voice from the Admin panel to enable it."
            )
    except Exception:
        logger.error("Could not send welcome voice note:\n%s", traceback.format_exc())

async def getfileid_catcher(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return
    msg = update.message
    if msg.photo:
        # Get the largest photo
        photo = msg.photo[-1]
        await msg.reply_text(f"🖼️ PHOTO_FILE_ID:\n`{photo.file_id}`", parse_mode="Markdown")
    elif msg.video:
        await msg.reply_text(f"🎬 VIDEO_FILE_ID:\n`{msg.video.file_id}`", parse_mode="Markdown")
    elif msg.voice:
        await msg.reply_text(f"🎙️ VOICE_FILE_ID:\n`{msg.voice.file_id}`", parse_mode="Markdown")

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    # Show current mode
    mode = "📸 Photo" if RUNTIME.get("use_photo", True) else "🎥 Video"
    await update.message.reply_text(
        f"🛠️ Admin Panel\n\nCurrent Media Mode: {mode}",
        reply_markup=build_admin_keyboard()
    )

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await query.answer("Not authorized.", show_alert=True)
        return
    await query.answer()
    data = query.data

    if data == "adm_back":
        mode = "📸 Photo" if RUNTIME.get("use_photo", True) else "🎥 Video"
        await query.message.edit_text(
            f"🛠️ Admin Panel\\n\\nCurrent Media Mode: {mode}",
            reply_markup=build_admin_keyboard(),
        )
        return

    if data == "adm_slots":
        await query.message.edit_text(
            "📦 Channel Slots Manager\\n\\n"
            "Add, remove, rename, or change the URL of any slot.",
            reply_markup=build_slots_keyboard(),
        )
        return

    if data == "adm_channel_links":
        await query.message.edit_text(
            "🔗 Set channel Links\\n\\n"
            "Select a channel to change its link or remove the channel.",
            reply_markup=build_channel_links_keyboard(),
        )
        return

    if data.startswith("adm_channel_link_set_"):
        key = data[len("adm_channel_link_set_"):]
        slot = next((s for s in sync_slots() if s["key"] == key), None)
        if not slot:
            await query.message.reply_text("❌ Channel not found.")
            return

        context.user_data["pending_action"] = f"channel_link_set_{key}"
        await query.message.reply_text(
            f"🔗 Set Link — {slot['name']}\\n\\n"
            f"Current: {slot['url'] or 'No link set'}\\n\\n"
            "Send the new URL starting with https:// or /cancel."
        )
        return

    if data.startswith("adm_channel_link_remove_"):
        key = data[len("adm_channel_link_remove_"):]
        slots = sync_slots()
        new_slots = [s for s in slots if s["key"] != key]

        if len(new_slots) == len(slots):
            await query.message.reply_text("❌ Channel not found.")
            return

        save_slots(new_slots)
        await query.message.edit_text(
            "✅ Channel removed.",
            reply_markup=build_channel_links_keyboard(),
        )
        return

    if data == "slot_add":
        context.user_data["pending_action"] = "slot_add_name"
        await query.message.reply_text("➕ Send new slot name. Example: Channel 8\\n/cancel")
        return

    if data.startswith("slot_remove_"):
        key = data[len("slot_remove_"):]
        slots = [s for s in sync_slots() if s["key"] != key]
        save_slots(slots)
        await query.message.edit_text("✅ Slot removed.", reply_markup=build_slots_keyboard())
        return

    if data == "slot_name_edit":
        await query.message.edit_text(
            "✏️ Edit Slot Name\n\nSelect the slot whose name you want to change.",
            reply_markup=build_slot_name_keyboard(),
        )
        return

    if data.startswith("slot_name_select_"):
        key = data[len("slot_name_select_"):]
        slot = next((s for s in sync_slots() if s["key"] == key), None)
        if not slot:
            await query.answer("❌ Slot not found.", show_alert=True)
            return
        context.user_data["slot_key"] = key
        context.user_data["pending_action"] = "slot_name_only"
        await query.message.reply_text(
            f"✏️ Current Slot Name: {slot['name']}\n\n"
            "Write here your slot name\n/cancel"
        )
        return

    if data.startswith("slot_edit_"):
        key = data[len("slot_edit_"):]
        slot = next((s for s in sync_slots() if s["key"] == key), None)
        if not slot:
            await query.message.reply_text("❌ Slot not found.")
            return
        context.user_data["slot_key"] = key
        context.user_data["pending_action"] = "slot_name_only"
        await query.message.reply_text(
            f"✏️ Current Slot Name: {slot['name']}\n\n"
            "Write here your slot name\n/cancel"
        )
        return

    if data == "adm_voice":
        cfg = load_voice_config()
        status = "ON" if cfg.get("caption_enabled", True) else "OFF"
        await query.message.edit_text(
            f"🎙️ Voice Settings\\n\\nCaption: {status}\\n"
            f"Text: {cfg.get('caption_text', '𝐕𝐨𝐢𝐜𝐞 𝐌𝐞𝐬𝐬𝐚𝐠𝐞')}",
            reply_markup=build_voice_keyboard(),
        )
        return

    if data == "adm_remove_voice":
        RUNTIME["voice_file_id"] = ""
        save_config(RUNTIME)
        await query.message.edit_text(
            "✅ Voice removed. /start will no longer send voice.",
            reply_markup=build_voice_keyboard(),
        )
        return

    if data == "adm_edit_voice_text":
        context.user_data["pending_action"] = "edit_voice_text"
        await query.message.reply_text("✏️ Send new voice caption text. /cancel")
        return

    if data == "adm_toggle_voice_caption":
        cfg = load_voice_config()
        cfg["caption_enabled"] = not cfg.get("caption_enabled", True)
        save_voice_config(cfg)
        await query.message.edit_text("✅ Voice caption setting updated.", reply_markup=build_voice_keyboard())
        return

    if data in ("adm_get_key", "adm_check_join"):
        link_key = "get_key" if data == "adm_get_key" else "check_joined"
        label = "GET KEY" if link_key == "get_key" else "Check Joined"
        context.user_data["pending_action"] = f"edit_link_{link_key}"
        await query.message.reply_text(
            f"🔗 {label} Link\\n\\nCurrent: {get_link(link_key)}\\n"
            "Send new URL starting with https:// or /cancel."
        )
        return

    if data == "adm_edit_links":
        await query.message.edit_text("🔗 Link Settings", reply_markup=build_link_settings_keyboard())
        return

    if data == "adm_total_users":
        await query.message.reply_text(f"👥 Total Users: {len(load_users())}")
        return

    if data == "adm_broadcast":
        context.user_data["pending_action"] = "broadcast"
        await query.message.reply_text(
            "📢 Send the message (text/photo/video/etc.) to broadcast."
        )
        return

    if data == "adm_add_admin":
        context.user_data["pending_action"] = "add_admin"
        await query.message.reply_text("➕ Send the user ID to add as admin.")
        return

    if data == "adm_remove_admin":
        context.user_data["pending_action"] = "remove_admin"
        await query.message.reply_text("➖ Send the user ID to remove from admins.")
        return

    if data == "adm_set_photo":
        context.user_data["pending_action"] = "set_photo"
        await query.message.reply_text("🖼️ Send the new photo.")
        return

    if data == "adm_set_video":
        context.user_data["pending_action"] = "set_video"
        await query.message.reply_text("🎬 Send the new video.")
        return

    if data == "adm_set_voice":
        context.user_data["pending_action"] = "set_voice"
        await query.message.reply_text("🎙️ Send the new voice note.")
        return

    if data == "adm_use_photo":
        RUNTIME["use_photo"] = True
        save_config(RUNTIME)
        await query.message.edit_text("✅ Now using PHOTO.", reply_markup=build_admin_keyboard())
        return

    if data == "adm_use_video":
        RUNTIME["use_photo"] = False
        save_config(RUNTIME)
        await query.message.edit_text("✅ Now using VIDEO.", reply_markup=build_admin_keyboard())
        return

async def admin_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles follow-up after Broadcast / Add Admin / Remove Admin, and file_id capture."""
    user_id = update.effective_user.id
    pending = context.user_data.get("pending_action")

    # Let OWNER grab file_ids by forwarding photo/video/voice
    if (
        user_id == OWNER_ID
        and not pending
        and update.message
        and (update.message.photo or update.message.video or update.message.voice)
    ):
        await getfileid_catcher(update, context)
        return

    if not is_admin(user_id):
        return

    if not pending:
        return
    
    # Dedicated channel-link editor from "🔗 Set channel Links".
    if pending.startswith("channel_link_set_"):
        key = pending.replace("channel_link_set_", "", 1)
        new_url = (update.message.text or "").strip()

        if new_url.lower() == "/cancel":
            context.user_data.pop("pending_action", None)
            await update.message.reply_text("❌ Channel link editing cancelled.")
            return

        if not new_url.startswith(("https://", "http://")):
            await update.message.reply_text(
                "❌ Invalid URL. Send https://... or /cancel."
            )
            return

        slots = sync_slots()
        found = False
        channel_name = key

        for slot in slots:
            if slot["key"] == key:
                slot["url"] = new_url
                channel_name = slot["name"]
                found = True
                break

        context.user_data.pop("pending_action", None)

        if not found:
            await update.message.reply_text("❌ Channel not found.")
            return

        save_slots(slots)
        await update.message.reply_text(
            f"✅ {channel_name} link updated.\\n{new_url}"
        )
        return

    # Independent link editing for GET KEY and Check Joined.
    if pending.startswith("edit_link_"):
        link_key = pending.replace("edit_link_", "")
        new_url = (update.message.text or "").strip()
        if new_url.lower() == "/cancel":
            context.user_data.pop("pending_action", None)
            await update.message.reply_text("❌ Link editing cancelled.")
            return
        if not new_url.startswith(("https://", "http://")):
            await update.message.reply_text("❌ Invalid URL. Send https://... or /cancel.")
            return
        update_link(link_key, new_url)
        context.user_data.pop("pending_action", None)
        label = "GET KEY" if link_key == "get_key" else "Check Joined"
        await update.message.reply_text(f"✅ {label} link updated.\\n{new_url}")
        return

    if pending == "slot_add_name":
        name = (update.message.text or "").strip()
        if name.lower() == "/cancel":
            context.user_data.pop("pending_action", None)
            await update.message.reply_text("❌ Cancelled.")
            return
        if not name:
            await update.message.reply_text("❌ Name cannot be empty.")
            return
        context.user_data["slot_name"] = name
        context.user_data["pending_action"] = "slot_add_url"
        await update.message.reply_text("🔗 Now send slot URL. /cancel")
        return

    if pending == "slot_add_url":
        url = (update.message.text or "").strip()
        if url.lower() == "/cancel":
            context.user_data.clear()
            await update.message.reply_text("❌ Cancelled.")
            return
        if not url.startswith(("https://", "http://")):
            await update.message.reply_text("❌ Invalid URL. Send https://... or /cancel.")
            return
        slots = sync_slots()
        used = {s["key"] for s in slots}
        number = 1
        while f"channel_{number}" in used:
            number += 1
        name = context.user_data.pop("slot_name")
        slots.append({"key": f"channel_{number}", "name": name, "url": url})
        save_slots(slots)
        context.user_data.pop("pending_action", None)
        await update.message.reply_text(f"✅ Slot added: {name}\\n{url}")
        return

    if pending == "slot_name_only":
        name = (update.message.text or "").strip()
        if name.lower() == "/cancel":
            context.user_data.clear()
            await update.message.reply_text("❌ Cancelled.")
            return
        if not name:
            await update.message.reply_text("❌ Slot name cannot be empty.")
            return

        key = context.user_data.get("slot_key")
        slots = sync_slots()
        found = False
        for slot in slots:
            if slot["key"] == key:
                slot["name"] = name
                found = True
                break

        context.user_data.clear()
        if not found:
            await update.message.reply_text("❌ Slot not found.")
            return

        save_slots(slots)
        await update.message.reply_text("✅ Your Slot name successfully changed")
        return

    if pending == "slot_edit_name":
        context.user_data["pending_action"] = "slot_name_only"
        await update.message.reply_text("Write here your slot name\n/cancel")
        return

    if pending == "slot_edit_url":
        context.user_data["pending_action"] = "slot_name_only"
        await update.message.reply_text("Write here your slot name\n/cancel")
        return

    if pending == "edit_voice_text":
        text = (update.message.text or "").strip()
        if text.lower() == "/cancel":
            context.user_data.pop("pending_action", None)
            await update.message.reply_text("❌ Cancelled.")
            return
        if not text:
            await update.message.reply_text("❌ Voice text cannot be empty.")
            return
        cfg = load_voice_config()
        cfg["caption_text"] = text
        cfg["caption_enabled"] = True
        save_voice_config(cfg)
        context.user_data.pop("pending_action", None)
        await update.message.reply_text("✅ Voice text updated.")
        return

    if pending == "set_photo":
        if not update.message.photo:
            await update.message.reply_text("❌ Ye photo nahi hai. Ek photo file bhejo.")
            return
        # Get the largest photo
        photo = update.message.photo[-1]
        RUNTIME["photo_file_id"] = photo.file_id
        RUNTIME["use_photo"] = True  # Auto switch to photo
        save_config(RUNTIME)
        await update.message.reply_text("✅ Photo set ho gaya! Ab /start par photo + text + buttons aayega.")

    elif pending == "set_video":
        if not update.message.video:
            await update.message.reply_text("❌ Ye video nahi hai. Ek video file bhejo.")
            return
        RUNTIME["video_file_id"] = update.message.video.file_id
        RUNTIME["use_photo"] = False  # Auto switch to video
        save_config(RUNTIME)
        await update.message.reply_text("✅ Video set ho gaya! Ab /start par video + text + buttons aayega.")

    elif pending == "set_voice":
        if not update.message.voice:
            await update.message.reply_text(
                "❌ Ye voice message nahi hai. Mic button dabakar record karke bhejo, "
                "ya audio file mat bhejo — sirf voice note chahiye."
            )
            return
        RUNTIME["voice_file_id"] = update.message.voice.file_id
        save_config(RUNTIME)
        await update.message.reply_text(
            "✅ Voice message set ho gaya! Ab /start par yahi jayega "
            "**premium emoji caption ke sath**."
        )

    elif pending == "broadcast":
        users = load_users()
        sent, failed = 0, 0
        for uid in users:
            try:
                await context.bot.copy_message(
                    chat_id=uid,
                    from_chat_id=update.effective_chat.id,
                    message_id=update.message.message_id,
                )
                sent += 1
            except Exception:
                failed += 1
        await update.message.reply_text(f"✅ Broadcast done. Sent: {sent}, Failed: {failed}")

    elif pending in ("add_admin", "remove_admin"):
        try:
            target_id = int(update.message.text.strip())
        except (ValueError, AttributeError):
            await update.message.reply_text("❌ Please send a valid numeric user ID.")
            return
        admins = load_admins()
        if pending == "add_admin":
            admins.add(target_id)
            save_admins(admins)
            await update.message.reply_text(f"✅ {target_id} added as admin.")
        else:
            if target_id == OWNER_ID:
                await update.message.reply_text("❌ Cannot remove the owner.")
            else:
                admins.discard(target_id)
                save_admins(admins)
                await update.message.reply_text(f"✅ {target_id} removed from admins.")

    context.user_data.pop("pending_action", None)

# ---------------------------------------------------------------------------
# RENDER WEB SERVICE HEALTH PORT
# ---------------------------------------------------------------------------
class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Telegram bot is running")

    def log_message(self, format, *args):
        return


def start_health_server():
    port = int(os.getenv("PORT", "10000"))
    server = HTTPServer(("0.0.0.0", port), _HealthHandler)
    logger.info("Render health server listening on 0.0.0.0:%s", port)
    server.serve_forever()


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------
def main():
    if not ADMINS_FILE.exists():
        save_admins({OWNER_ID, ADMIN_ID})
    
    if not LINKS_CONFIG_FILE.exists():
        save_links(DEFAULT_LINKS)
    if not SLOTS_CONFIG_FILE.exists():
        save_slots(DEFAULT_SLOTS)
    if not VOICE_CONFIG_FILE.exists():
        save_voice_config({"caption_enabled": True, "caption_text": "𝐕𝐨𝐢𝐜𝐞 𝐌𝐞𝐬𝐬𝐚𝐠𝐞"})

    if not BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN is not set. Add BOT_TOKEN in Render > Environment."
        )

    threading.Thread(target=start_health_server, daemon=True).start()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(
        CallbackQueryHandler(admin_callback, pattern=r"^(adm_|edit_link_|slot_)")
    )
    app.add_handler(MessageHandler(filters.ALL & filters.ChatType.PRIVATE, admin_text_input))

    logger.info("Bot starting...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
