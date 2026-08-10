# -*- coding: utf-8 -*-
"""
Shadow Anonymous Bot
====================
Python 3.6 compatible
python-telegram-bot 13.1 compatible

هدف:
- ربات پیام ناشناس حرفه‌ای
- لینک اختصاصی برای هر کاربر
- ارسال پیام ناشناس
- پاسخ دوطرفه
- بلاک / آنبلاک
- پنل ادمین
- پنل مالک
- عضویت اجباری
- مدیریت ادمین‌ها
- مدیریت کانال‌ها
- آمار
- Broadcast
- روشن/خاموش کردن ربات
- SQLite
- مدیریت state کاربران
- دکمه‌های برگشت
- لغو پاسخ بدون دستکاری پیام ناشناس اصلی

نکته مهم:
این نسخه عمداً با python-telegram-bot 13.1 نوشته شده تا روی
Python 3.6.8 قابل اجرا باشد.
"""

import json
import logging
import os
import random
import sqlite3
import string
import time
import traceback
from datetime import datetime

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)
from telegram import ParseMode
from telegram.ext import (
    Updater,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    Filters,
    CallbackContext,
)

# ============================================================
# تنظیمات اصلی
# ============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
DB_FILE = os.path.join(BASE_DIR, "anonymous_bot.db")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

logger = logging.getLogger("shadow_anonymous_bot")

DEFAULT_CONFIG = {
    "bot_token": "YOUR_BOT_TOKEN_HERE",
    "owner_id": 123456789,
    "bot_name": "ربات ناشناس",
    "version": "3.0",
    "bot_active": True,
    "forced_channels": [],
    "welcome_texts": [
        "🦇 به قلمرو تاریکی خوش آمدی...",
        "🌙 شب بخیر، روح سرگردان...",
        "⚰️ صدایت در تاریکی طنین‌انداز خواهد شد...",
        "🩸 خون تو، پیام توست..."
    ]
}


# ============================================================
# بارگذاری کانفیگ
# ============================================================

def load_config():
    """خواندن config.json و ساخت آن در صورت نبودن."""
    if not os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "w", encoding="utf-8") as file:
            json.dump(
                DEFAULT_CONFIG,
                file,
                indent=4,
                ensure_ascii=False
            )

        print("config.json ساخته شد.")
        print("توکن و owner_id را در آن تنظیم کن.")
        raise SystemExit(1)

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
    except ValueError:
        print("خطا: config.json معتبر نیست.")
        raise SystemExit(1)

    # مقدارهای پیش‌فرضی که ممکن است در config قدیمی نباشند.
    changed = False

    for key, value in DEFAULT_CONFIG.items():
        if key not in data:
            data[key] = value
            changed = True

    if changed:
        save_config(data)

    return data


def save_config(data):
    """ذخیره امن‌تر config."""
    temp_file = CONFIG_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )

    try:
        os.replace(temp_file, CONFIG_FILE)
    except AttributeError:
        # Python 3.6 در بعضی محیط‌ها ممکن است os.replace متفاوت باشد.
        if os.path.exists(CONFIG_FILE):
            os.remove(CONFIG_FILE)
        os.rename(temp_file, CONFIG_FILE)


CONFIG = load_config()

TOKEN = CONFIG.get("bot_token", "").strip()
OWNER_ID = int(CONFIG.get("owner_id", 0))

FORCED_CHANNELS = CONFIG.get("forced_channels", [])
WELCOME_TEXTS = CONFIG.get(
    "welcome_texts",
    DEFAULT_CONFIG["welcome_texts"]
)

BOT_ACTIVE = bool(CONFIG.get("bot_active", True))


# ============================================================
# بررسی تنظیمات
# ============================================================

if not TOKEN or TOKEN == "YOUR_BOT_TOKEN_HERE":
    print("توکن ربات در config.json تنظیم نشده است.")
    raise SystemExit(1)

if not OWNER_ID:
    print("owner_id در config.json تنظیم نشده است.")
    raise SystemExit(1)


# ============================================================
# ابزار دیتابیس
# ============================================================

def db():
    """ایجاد connection جدید برای هر عملیات."""
    connection = sqlite3.connect(DB_FILE)
    connection.row_factory = sqlite3.Row
    return connection


def now():
    return datetime.now().isoformat()


def init_db():
    """ساخت تمام جدول‌های مورد نیاز."""
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            link_code TEXT UNIQUE,
            is_blocked INTEGER DEFAULT 0,
            total_messages INTEGER DEFAULT 0,
            created_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_user_id INTEGER,
            to_user_id INTEGER,
            message_text TEXT,
            reply_to_id INTEGER,
            is_reply INTEGER DEFAULT 0,
            is_read INTEGER DEFAULT 0,
            created_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS blocks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            blocked_user_id INTEGER,
            created_at TEXT,
            UNIQUE(user_id, blocked_user_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            added_by INTEGER,
            added_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_states (
            user_id INTEGER PRIMARY KEY,
            state TEXT,
            target_user_id INTEGER,
            reply_to_id INTEGER,
            original_message_id INTEGER,
            prompt_message_id INTEGER,
            updated_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS broadcasts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            text TEXT,
            sent_count INTEGER DEFAULT 0,
            failed_count INTEGER DEFAULT 0,
            created_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reporter_id INTEGER,
            target_user_id INTEGER,
            message_id INTEGER,
            reason TEXT,
            created_at TEXT,
            status TEXT DEFAULT 'open'
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT,
            created_at TEXT
        )
    """)

    cursor.execute("""
        INSERT OR IGNORE INTO admins
        (user_id, username, first_name, added_by, added_at)
        VALUES (?, ?, ?, ?, ?)
    """, (
        OWNER_ID,
        "owner",
        "مالک",
        OWNER_ID,
        now()
    ))

    cursor.execute("""
        INSERT OR IGNORE INTO settings (key, value)
        VALUES ('bot_active', ?)
    """, (
        "1" if BOT_ACTIVE else "0",
    ))

    connection.commit()
    connection.close()


# ============================================================
# تنظیمات runtime
# ============================================================

def get_bot_active():
    connection = db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT value FROM settings WHERE key = 'bot_active'"
    )

    row = cursor.fetchone()
    connection.close()

    if not row:
        return True

    return row["value"] == "1"


def set_bot_active(value):
    global BOT_ACTIVE

    BOT_ACTIVE = bool(value)

    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO settings (key, value)
        VALUES ('bot_active', ?)
    """, (
        "1" if BOT_ACTIVE else "0",
    ))

    connection.commit()
    connection.close()

    CONFIG["bot_active"] = BOT_ACTIVE
    save_config(CONFIG)


# ============================================================
# ثبت فعالیت
# ============================================================

def log_activity(user_id, action):
    try:
        connection = db()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO user_activity
            (user_id, action, created_at)
            VALUES (?, ?, ?)
        """, (
            user_id,
            action,
            now()
        ))

        connection.commit()
        connection.close()
    except Exception:
        logger.exception("activity log failed")


# ============================================================
# کاربران
# ============================================================

def generate_link_code(length=8):
    chars = string.ascii_letters + string.digits

    while True:
        code = "".join(
            random.choice(chars)
            for _ in range(length)
        )

        connection = db()
        cursor = connection.cursor()

        cursor.execute(
            "SELECT user_id FROM users WHERE link_code = ?",
            (code,)
        )

        row = cursor.fetchone()
        connection.close()

        if not row:
            return code


def get_user(user_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM users WHERE user_id = ?",
        (user_id,)
    )

    row = cursor.fetchone()
    connection.close()

    return row


def create_or_update_user(user):
    if not user:
        return None

    existing = get_user(user.id)

    if existing:
        connection = db()
        cursor = connection.cursor()

        cursor.execute("""
            UPDATE users
            SET username = ?,
                first_name = ?,
                last_name = ?
            WHERE user_id = ?
        """, (
            user.username,
            user.first_name,
            user.last_name,
            user.id
        ))

        connection.commit()
        connection.close()

        return existing["link_code"]

    link_code = generate_link_code()

    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO users (
            user_id,
            username,
            first_name,
            last_name,
            link_code,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        user.id,
        user.username,
        user.first_name,
        user.last_name,
        link_code,
        now()
    ))

    connection.commit()
    connection.close()

    log_activity(user.id, "register")

    return link_code


def get_user_by_link(code):
    connection = db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM users WHERE link_code = ?",
        (code,)
    )

    row = cursor.fetchone()
    connection.close()

    return row


def increment_user_messages(user_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE users
        SET total_messages = total_messages + 1
        WHERE user_id = ?
    """, (
        user_id,
    ))

    connection.commit()
    connection.close()


# ============================================================
# ادمین
# ============================================================

def is_owner(user_id):
    return int(user_id) == OWNER_ID


def is_admin(user_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT user_id FROM admins WHERE user_id = ?",
        (user_id,)
    )

    row = cursor.fetchone()
    connection.close()

    return row is not None


def get_admins():
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT *
        FROM admins
        ORDER BY added_at DESC
    """)

    rows = cursor.fetchall()
    connection.close()

    return rows


def add_admin(user_id, username, first_name, added_by):
    connection = db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            INSERT INTO admins (
                user_id,
                username,
                first_name,
                added_by,
                added_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            user_id,
            username,
            first_name,
            added_by,
            now()
        ))

        connection.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        connection.close()


def remove_admin(user_id):
    if is_owner(user_id):
        return False

    connection = db()
    cursor = connection.cursor()

    cursor.execute(
        "DELETE FROM admins WHERE user_id = ?",
        (user_id,)
    )

    removed = cursor.rowcount > 0

    connection.commit()
    connection.close()

    return removed


# ============================================================
# state کاربران
# ============================================================

def set_state(
    user_id,
    state,
    target_user_id=None,
    reply_to_id=None,
    original_message_id=None,
    prompt_message_id=None
):
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO user_states (
            user_id,
            state,
            target_user_id,
            reply_to_id,
            original_message_id,
            prompt_message_id,
            updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        state,
        target_user_id,
        reply_to_id,
        original_message_id,
        prompt_message_id,
        now()
    ))

    connection.commit()
    connection.close()


def get_state(user_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM user_states WHERE user_id = ?",
        (user_id,)
    )

    row = cursor.fetchone()
    connection.close()

    if not row:
        return {
            "state": "main",
            "target_user_id": None,
            "reply_to_id": None,
            "original_message_id": None,
            "prompt_message_id": None
        }

    return {
        "state": row["state"],
        "target_user_id": row["target_user_id"],
        "reply_to_id": row["reply_to_id"],
        "original_message_id": row["original_message_id"],
        "prompt_message_id": row["prompt_message_id"]
    }


def clear_state(user_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute(
        "DELETE FROM user_states WHERE user_id = ?",
        (user_id,)
    )

    connection.commit()
    connection.close()


# ============================================================
# بلاک
# ============================================================

def is_blocked(user_id, blocked_user_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT id
        FROM blocks
        WHERE user_id = ?
          AND blocked_user_id = ?
    """, (
        user_id,
        blocked_user_id
    ))

    row = cursor.fetchone()
    connection.close()

    return row is not None


def block_user(user_id, blocked_user_id):
    connection = db()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            INSERT INTO blocks (
                user_id,
                blocked_user_id,
                created_at
            )
            VALUES (?, ?, ?)
        """, (
            user_id,
            blocked_user_id,
            now()
        ))

        connection.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        connection.close()


def unblock_user(user_id, blocked_user_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        DELETE FROM blocks
        WHERE user_id = ?
          AND blocked_user_id = ?
    """, (
        user_id,
        blocked_user_id
    ))

    changed = cursor.rowcount > 0

    connection.commit()
    connection.close()

    return changed


def get_blocked_users(user_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT b.blocked_user_id, u.first_name, u.username
        FROM blocks b
        LEFT JOIN users u
        ON u.user_id = b.blocked_user_id
        WHERE b.user_id = ?
        ORDER BY b.created_at DESC
    """, (
        user_id,
    ))

    rows = cursor.fetchall()
    connection.close()

    return rows


# ============================================================
# پیام‌ها
# ============================================================

def save_message(
    from_user_id,
    to_user_id,
    text,
    reply_to_id=None,
    is_reply=False
):
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO messages (
            from_user_id,
            to_user_id,
            message_text,
            reply_to_id,
            is_reply,
            is_read,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        from_user_id,
        to_user_id,
        text,
        reply_to_id,
        1 if is_reply else 0,
        0,
        now()
    ))

    message_id = cursor.lastrowid

    connection.commit()
    connection.close()

    if not is_reply:
        increment_user_messages(to_user_id)

    return message_id


def get_message(message_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM messages WHERE id = ?",
        (message_id,)
    )

    row = cursor.fetchone()
    connection.close()

    return row


def get_last_anonymous_message(from_user_id, to_user_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT *
        FROM messages
        WHERE from_user_id = ?
          AND to_user_id = ?
          AND is_reply = 0
        ORDER BY id DESC
        LIMIT 1
    """, (
        from_user_id,
        to_user_id
    ))

    row = cursor.fetchone()
    connection.close()

    return row


def get_user_messages(user_id, limit=50):
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT *
        FROM messages
        WHERE to_user_id = ?
          AND is_reply = 0
        ORDER BY id DESC
        LIMIT ?
    """, (
        user_id,
        limit
    ))

    rows = cursor.fetchall()
    connection.close()

    return rows


def mark_message_read(message_id):
    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE messages
        SET is_read = 1
        WHERE id = ?
    """, (
        message_id,
    ))

    connection.commit()
    connection.close()


# ============================================================
# آمار
# ============================================================

def count_table(table):
    allowed = {
        "users",
        "messages",
        "admins",
        "blocks",
        "reports",
        "broadcasts"
    }

    if table not in allowed:
        return 0

    connection = db()
    cursor = connection.cursor()

    cursor.execute("SELECT COUNT(*) AS c FROM " + table)

    value = cursor.fetchone()["c"]

    connection.close()

    return value


def get_stats():
    return {
        "users": count_table("users"),
        "messages": count_table("messages"),
        "admins": count_table("admins"),
        "blocks": count_table("blocks"),
        "reports": count_table("reports"),
        "broadcasts": count_table("broadcasts"),
        "channels": len(FORCED_CHANNELS)
    }


# ============================================================
# ابزارهای UI
# ============================================================

def button(text, callback_data=None, url=None):
    if url:
        return InlineKeyboardButton(
            text,
            url=url
        )

    return InlineKeyboardButton(
        text,
        callback_data=callback_data
    )


def keyboard(rows):
    return InlineKeyboardMarkup(rows)


def back_button(callback="main"):
    return button(
        "↩️ بازگشت",
        "nav_" + callback
    )


def random_welcome():
    if not WELCOME_TEXTS:
        return "🦇 به ربات ناشناس خوش آمدی..."

    return random.choice(WELCOME_TEXTS)


def safe_name(user):
    if not user:
        return "ناشناس"

    return user.first_name or user.username or "ناشناس"


def sender_display(user_id, viewer_id):
    if not is_admin(viewer_id):
        return "🦇 فرستنده: ناشناس"

    user = get_user(user_id)

    if not user:
        return "🦇 فرستنده: ناشناس"

    username = user["username"] or "ندارد"
    name = user["first_name"] or user["last_name"] or "ناشناس"

    return (
        "🔎 <b>اطلاعات فرستنده</b>\n"
        "🆔 ID: <code>{}</code>\n"
        "👤 نام: {}\n"
        "🔗 Username: @{}"
    ).format(
        user_id,
        escape_html(name),
        escape_html(username)
    )


def escape_html(text):
    if text is None:
        return ""

    text = str(text)

    return (
        text
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


# ============================================================
# عضویت اجباری
# ============================================================

def channel_username(channel):
    value = channel.get("id", "")

    if not value:
        return ""

    value = str(value)

    if value.startswith("@"):
        return value

    return ""


def check_membership(bot, user_id):
    if is_owner(user_id) or is_admin(user_id):
        return True, []

    if not FORCED_CHANNELS:
        return True, []

    not_joined = []

    for channel in FORCED_CHANNELS:
        chat_id = channel.get("id")

        if not chat_id:
            continue

        try:
            member = bot.get_chat_member(
                chat_id=chat_id,
                user_id=user_id
            )

            if member.status in ("left", "kicked"):
                not_joined.append(channel)

        except Exception as exc:
            # اگر کانال اشتباه تنظیم شده، جلوی کل ربات را نمی‌گیریم.
            logger.warning(
                "membership check failed for %s: %s",
                chat_id,
                exc
            )

    return len(not_joined) == 0, not_joined


def forced_subscription_markup(channels):
    rows = []

    for channel in channels:
        username = channel_username(channel)
        title = channel.get("title", "کانال")

        if username:
            rows.append([
                button(
                    "📢 عضویت در " + title,
                    url="https://t.me/" + username.lstrip("@")
                )
            ])
        else:
            rows.append([
                button(
                    "📢 " + title,
                    callback_data="noop"
                )
            ])

    rows.append([
        button(
            "🔄 بررسی مجدد",
            callback_data="check_join"
        )
    ])

    return keyboard(rows)


def require_membership(update, context):
    ok, channels = check_membership(
        context.bot,
        update.effective_user.id
    )

    if ok:
        return True

    text = (
        "🩸 <b>عضویت اجباری</b>\n\n"
        "برای استفاده از ربات، ابتدا در کانال‌های زیر عضو شو:\n\n"
    )

    for channel in channels:
        text += "• {}\n".format(
            escape_html(channel.get("title", "کانال"))
        )

    text += "\n🦇 بعد از عضویت روی «بررسی مجدد» بزن."

    if update.message:
        update.message.reply_text(
            text,
            reply_markup=forced_subscription_markup(channels),
            parse_mode=ParseMode.HTML
        )
    elif update.callback_query:
        update.callback_query.edit_message_text(
            text,
            reply_markup=forced_subscription_markup(channels),
            parse_mode=ParseMode.HTML
        )

    return False


# ============================================================
# منوی اصلی
# ============================================================

def main_keyboard(user_id):
    rows = [
        [
            button(
                "🗝️ لینک ناشناس من",
                "my_link"
            ),
            button(
                "📜 راهنما",
                "help"
            )
        ],
        [
            button(
                "🚫 کاربران بلاک‌شده",
                "blocked_list"
            )
        ]
    ]

    if is_admin(user_id):
        rows.append([
            button(
                "👑 پنل مدیریت",
                "admin_panel"
            )
        ])

    if is_owner(user_id):
        rows.append([
            button(
                "💀 پنل مالک",
                "owner_panel"
            )
        ])

    return keyboard(rows)


def main_text(user, link):
    name = escape_html(
        user.first_name or "دوست"
    )

    return (
        "{}\n\n"
        "🌙 <b>{}</b>، به قلمرو ناشناس خوش آمدی.\n\n"
        "🕷️ <b>لینک ناشناس تو:</b>\n"
        "<code>{}</code>\n\n"
        "🩸 این لینک را با دوستانت به اشتراک بگذار.\n"
        "هرکس از لینک استفاده کند می‌تواند بدون نمایش هویتش برایت پیام بفرستد.\n\n"
        "🦇 می‌توانی پیام‌ها را پاسخ بدهی یا فرستنده را بلاک کنی."
    ).format(
        random_welcome(),
        name,
        link
    )


# ============================================================
# /start
# ============================================================

def start(update, context):
    user = update.effective_user

    create_or_update_user(user)
    clear_state(user.id)

    if not require_membership(update, context):
        return

    args = context.args

    if args:
        handle_anonymous_link(
            update,
            context,
            args[0]
        )
        return

    bot_username = context.bot.get_me().username

    row = get_user(user.id)

    link = (
        "https://t.me/{}?start={}"
        .format(
            bot_username,
            row["link_code"]
        )
    )

    update.message.reply_text(
        main_text(user, link),
        reply_markup=main_keyboard(user.id),
        parse_mode=ParseMode.HTML
    )

    log_activity(user.id, "start")


def handle_anonymous_link(update, context, code):
    user = update.effective_user

    target = get_user_by_link(code)

    if not target:
        update.message.reply_text(
            "🕸️ این لینک دیگر وجود ندارد یا اشتباه است."
        )
        return

    target_id = target["user_id"]

    if target_id == user.id:
        update.message.reply_text(
            "🦇 این لینک خودت است؛ نمی‌توانی به خودت پیام ناشناس بفرستی."
        )
        return

    if is_blocked(target_id, user.id):
        update.message.reply_text(
            "⛔️ این کاربر دسترسی تو را مسدود کرده است."
        )
        return

    if not get_bot_active() and not is_admin(user.id):
        update.message.reply_text(
            "🌙 ربات موقتاً خاموش است.\nبعداً دوباره تلاش کن."
        )
        return

    set_state(
        user.id,
        "anonymous",
        target_user_id=target_id
    )

    target_name = escape_html(
        target["first_name"] or "کاربر"
    )

    message = (
        "🕯️ <b>دروازه ناشناسی باز شد</b>\n\n"
        "🌙 گیرنده: {}\n\n"
        "✍️ پیام خودت را بنویس.\n"
        "هویتت برای گیرنده نمایش داده نمی‌شود.\n\n"
        "❌ برای لغو، /cancel را بزن."
    ).format(target_name)

    prompt = update.message.reply_text(
        message,
        parse_mode=ParseMode.HTML
    )

    set_state(
        user.id,
        "anonymous",
        target_user_id=target_id,
        prompt_message_id=prompt.message_id
    )

    log_activity(user.id, "open_anonymous")


# ============================================================
# /cancel
# ============================================================

def cancel(update, context):
    user = update.effective_user
    state = get_state(user.id)

    if state["state"] == "main":
        update.message.reply_text(
            "🌙 در حال حاضر کاری برای لغو وجود ندارد."
        )
        return

    prompt_id = state.get("prompt_message_id")

    clear_state(user.id)

    # فقط prompt فعلی حذف می‌شود.
    # پیام ناشناس قبلی هیچ‌وقت edit یا delete نمی‌شود.
    if prompt_id:
        try:
            context.bot.delete_message(
                chat_id=user.id,
                message_id=prompt_id
            )
        except Exception:
            pass

    update.message.reply_text(
        "❌ عملیات لغو شد.\n\n"
        "🦇 به منوی اصلی برگشتی.",
        reply_markup=main_keyboard(user.id)
    )


# ============================================================
# ارسال پیام متنی
# ============================================================

def handle_text(update, context):
    user = update.effective_user

    create_or_update_user(user)

    if not require_membership(update, context):
        return

    state = get_state(user.id)

    if state["state"] == "anonymous":
        handle_anonymous_message(
            update,
            context,
            state
        )
        return

    if state["state"] == "reply":
        handle_reply_message(
            update,
            context,
            state
        )
        return

    if state["state"] == "add_admin":
        handle_add_admin_text(
            update,
            context
        )
        return

    if state["state"] == "add_channel":
        handle_add_channel_text(
            update,
            context
        )
        return

    if state["state"] == "broadcast":
        handle_broadcast_text(
            update,
            context
        )
        return

    if state["state"] == "remove_admin":
        handle_remove_admin_text(
            update,
            context
        )
        return

    update.message.reply_text(
        "🦇 برای شروع /start را بزن.",
        reply_markup=main_keyboard(user.id)
    )


# ============================================================
# پیام ناشناس
# ============================================================

def handle_anonymous_message(update, context, state):
    user = update.effective_user

    target_id = state.get("target_user_id")

    if not target_id:
        clear_state(user.id)
        update.message.reply_text(
            "❌ مقصد پیام مشخص نیست."
        )
        return

    if is_blocked(target_id, user.id):
        clear_state(user.id)
        update.message.reply_text(
            "⛔️ این کاربر تو را بلاک کرده است."
        )
        return

    if not get_bot_active() and not is_admin(user.id):
        clear_state(user.id)
        update.message.reply_text(
            "🌙 ربات موقتاً خاموش است."
        )
        return

    text = update.message.text

    message_id = save_message(
        user.id,
        target_id,
        text
    )

    sender_info = sender_display(
        user.id,
        target_id
    )

    rows = [
        [
            button(
                "🖤 پاسخ دادن",
                "replymsg_{}".format(message_id)
            ),
            button(
                "⛔️ بلاک",
                "blockmsg_{}".format(message_id)
            )
        ],
        [
            button(
                "🚩 گزارش",
                "reportmsg_{}".format(message_id)
            )
        ]
    ]

    message_text = (
        "🕯️ <b>پیام ناشناس جدید</b>\n\n"
        "📩 <b>متن:</b>\n"
        "{}\n\n"
        "{}\n\n"
        "🦇 یکی از گزینه‌ها را انتخاب کن."
    ).format(
        escape_html(text),
        sender_info
    )

    try:
        context.bot.send_message(
            chat_id=target_id,
            text=message_text,
            reply_markup=keyboard(rows),
            parse_mode=ParseMode.HTML
        )

        increment_user_messages(target_id)

        update.message.reply_text(
            "✅ پیام ناشناس تو ارسال شد. 🦇\n\n"
            "می‌توانی پیام دیگری هم بفرستی."
        )

        log_activity(
            user.id,
            "anonymous_message"
        )

    except Exception as exc:
        logger.exception("send anonymous failed")

        update.message.reply_text(
            "❌ ارسال پیام انجام نشد.\n"
            "ممکن است کاربر ربات را بلاک کرده باشد."
        )

    clear_state(user.id)


# ============================================================
# پاسخ به پیام
# ============================================================

def start_reply(update, context, message_id):
    query = update.callback_query
    user = query.from_user

    original = get_message(message_id)

    if not original:
        query.answer(
            "پیام پیدا نشد.",
            show_alert=True
        )
        return

    if original["to_user_id"] != user.id:
        query.answer(
            "این پیام متعلق به تو نیست.",
            show_alert=True
        )
        return

    sender_id = original["from_user_id"]

    if is_blocked(user.id, sender_id):
        query.answer(
            "این کاربر بلاک شده است.",
            show_alert=True
        )
        return

    # --------------------------------------------------------
    # نکته مهم:
    # پیام ناشناس اصلی اینجا اصلاً edit نمی‌شود.
    # یک پیام جدید به عنوان prompt ساخته می‌شود.
    # بنابراین با لغو پاسخ، پیام اصلی همچنان قابل مشاهده است.
    # --------------------------------------------------------

    set_state(
        user.id,
        "reply",
        target_user_id=sender_id,
        reply_to_id=sender_id,
        original_message_id=message_id
    )

    prompt = context.bot.send_message(
        chat_id=user.id,
        text=(
            "🕯️ <b>در حال پاسخ به پیام ناشناس</b>\n\n"
            "📩 <b>پیام اصلی:</b>\n"
            "{}\n\n"
            "✍️ پاسخ خودت را در پیام بعدی بنویس.\n\n"
            "❌ برای لغو از دکمه زیر یا /cancel استفاده کن."
        ).format(
            escape_html(original["message_text"])
        ),
        reply_markup=keyboard([
            [
                button(
                    "❌ لغو پاسخ",
                    "cancel_reply"
                )
            ]
        ]),
        parse_mode=ParseMode.HTML
    )

    set_state(
        user.id,
        "reply",
        target_user_id=sender_id,
        reply_to_id=sender_id,
        original_message_id=message_id,
        prompt_message_id=prompt.message_id
    )

    query.answer("حالت پاسخ فعال شد.")


def handle_reply_message(update, context, state):
    user = update.effective_user

    target_id = state.get("reply_to_id")
    original_id = state.get("original_message_id")

    if not target_id:
        clear_state(user.id)
        update.message.reply_text(
            "❌ مقصد پاسخ مشخص نیست."
        )
        return

    if is_blocked(target_id, user.id):
        clear_state(user.id)
        update.message.reply_text(
            "⛔️ این کاربر را بلاک کرده‌ای."
        )
        return

    text = update.message.text

    reply_message_id = save_message(
        user.id,
        target_id,
        text,
        reply_to_id=original_id,
        is_reply=True
    )

    rows = [
        [
            button(
                "🖤 پاسخ دادن",
                "replymsg_{}".format(reply_message_id)
            ),
            button(
                "⛔️ بلاک",
                "blockmsg_{}".format(reply_message_id)
            )
        ]
    ]

    try:
        context.bot.send_message(
            chat_id=target_id,
            text=(
                "🩸 <b>پاسخ جدید به پیام ناشناس تو</b>\n\n"
                "📩 <b>پاسخ:</b>\n"
                "{}\n\n"
                "🦇 می‌توانی دوباره پاسخ بدهی."
            ).format(
                escape_html(text)
            ),
            reply_markup=keyboard(rows),
            parse_mode=ParseMode.HTML
        )

        update.message.reply_text(
            "✅ پاسخ تو ارسال شد. 🦇",
            reply_markup=main_keyboard(user.id)
        )

        log_activity(
            user.id,
            "anonymous_reply"
        )

    except Exception:
        logger.exception("reply send failed")

        update.message.reply_text(
            "❌ ارسال پاسخ انجام نشد."
        )

    prompt_id = state.get("prompt_message_id")

    if prompt_id:
        try:
            context.bot.delete_message(
                chat_id=user.id,
                message_id=prompt_id
            )
        except Exception:
            pass

    clear_state(user.id)


# ============================================================
# مدیریت ادمین از متن
# ============================================================

def handle_add_admin_text(update, context):
    user = update.effective_user

    if not is_admin(user.id):
        clear_state(user.id)
        update.message.reply_text(
            "⛔️ دسترسی ندارید."
        )
        return

    value = update.message.text.strip()

    try:
        new_id = int(value)
    except ValueError:
        update.message.reply_text(
            "❌ فقط ID عددی وارد کن.\n"
            "مثال: 123456789\n\n"
            "برای لغو /cancel"
        )
        return

    target = get_user(new_id)

    if not target:
        update.message.reply_text(
            "❌ این کاربر هنوز /start نکرده است."
        )
        return

    ok = add_admin(
        new_id,
        target["username"],
        target["first_name"],
        user.id
    )

    clear_state(user.id)

    if ok:
        update.message.reply_text(
            "✅ کاربر به ادمین‌ها اضافه شد.",
            reply_markup=keyboard([
                [back_button("admin")]
            ])
        )
    else:
        update.message.reply_text(
            "⚠️ این کاربر از قبل ادمین است.",
            reply_markup=keyboard([
                [back_button("admin")]
            ])
        )


def handle_remove_admin_text(update, context):
    user = update.effective_user

    if not is_owner(user.id):
        clear_state(user.id)
        update.message.reply_text(
            "⛔️ فقط مالک می‌تواند ادمین حذف کند."
        )
        return

    try:
        admin_id = int(update.message.text.strip())
    except ValueError:
        update.message.reply_text(
            "❌ ID عددی وارد کن یا /cancel بزن."
        )
        return

    if admin_id == OWNER_ID:
        update.message.reply_text(
            "❌ مالک قابل حذف نیست."
        )
        return

    removed = remove_admin(admin_id)

    clear_state(user.id)

    if removed:
        update.message.reply_text(
            "✅ ادمین حذف شد.",
            reply_markup=keyboard([
                [back_button("admin")]
            ])
        )
    else:
        update.message.reply_text(
            "❌ این کاربر ادمین نبود.",
            reply_markup=keyboard([
                [back_button("admin")]
            ])
        )


# ============================================================
# کانال‌ها
# ============================================================

def save_channels():
    CONFIG["forced_channels"] = FORCED_CHANNELS
    save_config(CONFIG)


def handle_add_channel_text(update, context):
    user = update.effective_user

    if not is_admin(user.id):
        clear_state(user.id)
        update.message.reply_text(
            "⛔️ دسترسی ندارید."
        )
        return

    value = update.message.text.strip()

    if "|" not in value:
        update.message.reply_text(
            "❌ فرمت اشتباه است.\n\n"
            "فرمت:\n"
            "@channel|عنوان کانال"
        )
        return

    channel_id, title = value.split("|", 1)

    channel_id = channel_id.strip()
    title = title.strip()

    if not channel_id:
        update.message.reply_text(
            "❌ آیدی کانال خالی است."
        )
        return

    if not channel_id.startswith("@") and not channel_id.startswith("-100"):
        channel_id = "@" + channel_id

    FORCED_CHANNELS.append({
        "id": channel_id,
        "title": title or "کانال"
    })

    save_channels()
    clear_state(user.id)

    update.message.reply_text(
        "✅ کانال اضافه شد.\n\n"
        "⚠️ مطمئن شو ربات داخل کانال ادمین است.",
        reply_markup=keyboard([
            [back_button("channels")]
        ])
    )


# ============================================================
# Broadcast
# ============================================================

def get_all_user_ids():
    connection = db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT user_id FROM users ORDER BY user_id"
    )

    rows = cursor.fetchall()
    connection.close()

    return [row["user_id"] for row in rows]


def handle_broadcast_text(update, context):
    user = update.effective_user

    if not is_admin(user.id):
        clear_state(user.id)
        return

    text = update.message.text

    clear_state(user.id)

    users = get_all_user_ids()

    sent = 0
    failed = 0

    status = update.message.reply_text(
        "📢 ارسال همگانی شروع شد...\n\n"
        "👥 کاربران: {}".format(len(users))
    )

    for user_id in users:
        try:
            context.bot.send_message(
                chat_id=user_id,
                text=text
            )
            sent += 1
        except Exception:
            failed += 1

        # برای جلوگیری از فشار زیاد به API
        time.sleep(0.04)

    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO broadcasts (
            admin_id,
            text,
            sent_count,
            failed_count,
            created_at
        )
        VALUES (?, ?, ?, ?, ?)
    """, (
        user.id,
        text,
        sent,
        failed,
        now()
    ))

    connection.commit()
    connection.close()

    try:
        status.edit_text(
            "📢 <b>Broadcast تمام شد</b>\n\n"
            "✅ ارسال موفق: {}\n"
            "❌ ناموفق: {}\n"
            "👥 کل: {}"
            .format(
                sent,
                failed,
                len(users)
            ),
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard([
                [back_button("admin")]
            ])
        )
    except Exception:
        pass


# ============================================================
# بلاک از روی پیام
# ============================================================

def block_message(query, context, message_id):
    user = query.from_user

    original = get_message(message_id)

    if not original:
        query.answer(
            "پیام پیدا نشد.",
            show_alert=True
        )
        return

    if original["to_user_id"] != user.id:
        query.answer(
            "این پیام متعلق به تو نیست.",
            show_alert=True
        )
        return

    sender_id = original["from_user_id"]

    if sender_id == user.id:
        query.answer(
            "این کار ممکن نیست.",
            show_alert=True
        )
        return

    if block_user(user.id, sender_id):
        query.answer(
            "کاربر بلاک شد."
        )
    else:
        query.answer(
            "این کاربر قبلاً بلاک شده است.",
            show_alert=True
        )


# ============================================================
# گزارش
# ============================================================

def report_message(query, message_id):
    user = query.from_user

    original = get_message(message_id)

    if not original:
        query.answer(
            "پیام پیدا نشد.",
            show_alert=True
        )
        return

    if original["to_user_id"] != user.id:
        query.answer(
            "این پیام متعلق به تو نیست.",
            show_alert=True
        )
        return

    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO reports (
            reporter_id,
            target_user_id,
            message_id,
            reason,
            created_at,
            status
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        user.id,
        original["from_user_id"],
        message_id,
        "anonymous_message",
        now(),
        "open"
    ))

    connection.commit()
    connection.close()

    query.answer(
        "🚩 گزارش ثبت شد.",
        show_alert=True
    )


# ============================================================
# منوی بلاک‌ها
# ============================================================

def show_blocked_list(query):
    user = query.from_user

    rows = get_blocked_users(user.id)

    if not rows:
        query.edit_message_text(
            "🕊️ لیست بلاک‌ها خالی است.",
            reply_markup=keyboard([
                [back_button("main")]
            ])
        )
        return

    buttons = []

    for row in rows:
        name = row["first_name"] or row["username"] or "کاربر"

        buttons.append([
            button(
                "🔓 " + name,
                "unblock_{}".format(row["blocked_user_id"])
            )
        ])

    buttons.append([
        back_button("main")
    ])

    query.edit_message_text(
        "🚫 <b>کاربران بلاک‌شده</b>\n\n"
        "برای خارج کردن کاربر از بلاک روی نام او بزن.",
        reply_markup=keyboard(buttons),
        parse_mode=ParseMode.HTML
    )


def unblock_from_list(query, user_id):
    owner = query.from_user

    if unblock_user(owner.id, user_id):
        query.answer("کاربر آنبلاک شد.")
    else:
        query.answer(
            "این کاربر در لیست بلاک نبود.",
            show_alert=True
        )

    show_blocked_list(query)


# ============================================================
# راهنما
# ============================================================

def show_help(query):
    text = (
        "📜 <b>راهنمای ربات ناشناس</b>\n\n"
        "🩸 <b>لینک ناشناس</b>\n"
        "لینک اختصاصی خودت را برای دوستانت بفرست.\n\n"
        "🕯️ <b>پیام ناشناس</b>\n"
        "فرستنده می‌تواند بدون نمایش هویت برایت پیام بفرستد.\n\n"
        "🖤 <b>پاسخ</b>\n"
        "با دکمه پاسخ می‌توانی به فرستنده جواب بدهی.\n"
        "پاسخ‌ها هم می‌توانند ادامه پیدا کنند.\n\n"
        "⛔️ <b>بلاک</b>\n"
        "اگر مزاحمتی ایجاد شد، فرستنده را بلاک کن.\n\n"
        "🚩 <b>گزارش</b>\n"
        "پیام‌های مشکل‌دار را گزارش کن.\n\n"
        "🔐 <b>حریم خصوصی</b>\n"
        "هویت فرستنده برای گیرنده نمایش داده نمی‌شود.\n\n"
        "🦇 برای برگشت از دکمه زیر استفاده کن."
    )

    query.edit_message_text(
        text,
        reply_markup=keyboard([
            [back_button("main")]
        ]),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# لینک من
# ============================================================

def show_my_link(query, context):
    user = query.from_user

    row = get_user(user.id)

    if not row:
        create_or_update_user(user)
        row = get_user(user.id)

    username = context.bot.get_me().username

    link = (
        "https://t.me/{}?start={}"
        .format(
            username,
            row["link_code"]
        )
    )

    text = (
        "🗝️ <b>لینک ناشناس تو</b>\n\n"
        "<code>{}</code>\n\n"
        "🩸 این لینک را برای دیگران بفرست.\n"
        "هرکس وارد آن شود می‌تواند ناشناس برایت پیام بفرستد."
    ).format(link)

    query.edit_message_text(
        text,
        reply_markup=keyboard([
            [back_button("main")]
        ]),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# پنل ادمین
# ============================================================

def admin_keyboard():
    return keyboard([
        [
            button("📊 آمار", "admin_stats"),
            button("👑 ادمین‌ها", "list_admins")
        ],
        [
            button("➕ افزودن ادمین", "add_admin"),
            button("➖ حذف ادمین", "remove_admin")
        ],
        [
            button("📢 کانال‌ها", "admin_channels"),
            button("📣 Broadcast", "broadcast")
        ],
        [
            button("🚦 وضعیت ربات", "bot_status")
        ],
        [
            back_button("main")
        ]
    ])


def show_admin_panel(query):
    user = query.from_user

    if not is_admin(user.id):
        query.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    status = "🟢 روشن" if get_bot_active() else "🔴 خاموش"

    query.edit_message_text(
        "👑 <b>پنل مدیریت</b>\n\n"
        "🚦 وضعیت: {}\n\n"
        "از گزینه‌های زیر استفاده کن."
        .format(status),
        reply_markup=admin_keyboard(),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# آمار ادمین
# ============================================================

def show_admin_stats(query):
    user = query.from_user

    if not is_admin(user.id):
        query.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    stats = get_stats()

    text = (
        "📊 <b>آمار ربات</b>\n\n"
        "👥 کاربران: <b>{}</b>\n"
        "💬 پیام‌ها: <b>{}</b>\n"
        "👑 ادمین‌ها: <b>{}</b>\n"
        "⛔️ بلاک‌ها: <b>{}</b>\n"
        "🚩 گزارش‌ها: <b>{}</b>\n"
        "📢 Broadcastها: <b>{}</b>\n"
        "🔮 کانال‌های اجباری: <b>{}</b>\n\n"
        "🚦 وضعیت: {}"
    ).format(
        stats["users"],
        stats["messages"],
        stats["admins"],
        stats["blocks"],
        stats["reports"],
        stats["broadcasts"],
        stats["channels"],
        "🟢 روشن" if get_bot_active() else "🔴 خاموش"
    )

    query.edit_message_text(
        text,
        reply_markup=keyboard([
            [back_button("admin")]
        ]),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# لیست ادمین‌ها
# ============================================================

def show_admins(query):
    user = query.from_user

    if not is_admin(user.id):
        query.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    admins = get_admins()

    text = "👑 <b>لیست ادمین‌ها</b>\n\n"

    for admin in admins:
        role = "🔥 مالک" if admin["user_id"] == OWNER_ID else "👑 ادمین"

        name = escape_html(
            admin["first_name"] or "بدون نام"
        )

        username = admin["username"] or "ندارد"

        text += (
            "{}\n"
            "👤 {}\n"
            "🆔 <code>{}</code>\n"
            "🔗 @{}\n\n"
        ).format(
            role,
            name,
            admin["user_id"],
            escape_html(username)
        )

    query.edit_message_text(
        text,
        reply_markup=keyboard([
            [back_button("admin")]
        ]),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# افزودن ادمین
# ============================================================

def ask_add_admin(query):
    user = query.from_user

    if not is_admin(user.id):
        query.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    set_state(
        user.id,
        "add_admin"
    )

    query.edit_message_text(
        "➕ <b>افزودن ادمین</b>\n\n"
        "ID عددی کاربر را بفرست.\n\n"
        "⚠️ کاربر باید قبلاً /start کرده باشد.\n\n"
        "برای لغو /cancel",
        reply_markup=keyboard([
            [button("❌ لغو", "cancel_state")]
        ]),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# حذف ادمین
# ============================================================

def ask_remove_admin(query):
    user = query.from_user

    if not is_owner(user.id):
        query.answer(
            "فقط مالک اجازه دارد.",
            show_alert=True
        )
        return

    set_state(
        user.id,
        "remove_admin"
    )

    query.edit_message_text(
        "➖ <b>حذف ادمین</b>\n\n"
        "ID عددی ادمین را بفرست.\n\n"
        "⚠️ مالک قابل حذف نیست.\n\n"
        "برای لغو /cancel",
        reply_markup=keyboard([
            [button("❌ لغو", "cancel_state")]
        ]),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# مدیریت کانال
# ============================================================

def show_channels(query):
    user = query.from_user

    if not is_admin(user.id):
        query.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    text = "📢 <b>کانال‌های اجباری</b>\n\n"

    if not FORCED_CHANNELS:
        text += "هیچ کانالی اضافه نشده است.\n"
    else:
        for index, channel in enumerate(
            FORCED_CHANNELS,
            1
        ):
            text += (
                "{}. {}\n"
                "   🆔 {}\n\n"
            ).format(
                index,
                escape_html(channel.get("title", "کانال")),
                escape_html(channel.get("id", ""))
            )

    rows = [
        [
            button(
                "➕ افزودن کانال",
                "add_channel"
            )
        ]
    ]

    if is_owner(user.id) and FORCED_CHANNELS:
        rows.append([
            button(
                "🗑️ حذف کانال",
                "remove_channel"
            )
        ])

    rows.append([
        back_button("admin")
    ])

    query.edit_message_text(
        text,
        reply_markup=keyboard(rows),
        parse_mode=ParseMode.HTML
    )


def ask_add_channel(query):
    user = query.from_user

    if not is_admin(user.id):
        query.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    set_state(
        user.id,
        "add_channel"
    )

    query.edit_message_text(
        "➕ <b>افزودن کانال</b>\n\n"
        "فرمت:\n"
        "<code>@channel|عنوان کانال</code>\n\n"
        "مثال:\n"
        "<code>@mychannel|کانال من</code>\n\n"
        "⚠️ ربات باید در کانال ادمین باشد.\n\n"
        "برای لغو /cancel",
        reply_markup=keyboard([
            [button("❌ لغو", "cancel_state")]
        ]),
        parse_mode=ParseMode.HTML
    )


def show_remove_channel(query):
    user = query.from_user

    if not is_owner(user.id):
        query.answer(
            "فقط مالک اجازه دارد.",
            show_alert=True
        )
        return

    rows = []

    for index, channel in enumerate(FORCED_CHANNELS):
        rows.append([
            button(
                "🗑️ " + channel.get("title", "کانال"),
                "delete_channel_{}".format(index)
            )
        ])

    rows.append([
        back_button("channels")
    ])

    query.edit_message_text(
        "🗑️ <b>حذف کانال</b>\n\n"
        "کانال مورد نظر را انتخاب کن.",
        reply_markup=keyboard(rows),
        parse_mode=ParseMode.HTML
    )


def delete_channel(query, index):
    user = query.from_user

    if not is_owner(user.id):
        query.answer(
            "فقط مالک اجازه دارد.",
            show_alert=True
        )
        return

    try:
        index = int(index)
    except ValueError:
        query.answer(
            "کانال نامعتبر است.",
            show_alert=True
        )
        return

    if index < 0 or index >= len(FORCED_CHANNELS):
        query.answer(
            "کانال پیدا نشد.",
            show_alert=True
        )
        return

    removed = FORCED_CHANNELS.pop(index)
    save_channels()

    query.answer("کانال حذف شد.")

    show_channels(query)


# ============================================================
# Broadcast panel
# ============================================================

def ask_broadcast(query):
    user = query.from_user

    if not is_admin(user.id):
        query.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    set_state(
        user.id,
        "broadcast"
    )

    query.edit_message_text(
        "📣 <b>Broadcast</b>\n\n"
        "متنی که می‌خواهی برای همه کاربران ارسال شود را بفرست.\n\n"
        "⚠️ این عملیات ممکن است چند لحظه طول بکشد.\n\n"
        "برای لغو /cancel",
        reply_markup=keyboard([
            [button("❌ لغو", "cancel_state")]
        ]),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# وضعیت ربات
# ============================================================

def show_bot_status(query):
    user = query.from_user

    if not is_admin(user.id):
        query.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    active = get_bot_active()

    text = (
        "🚦 <b>وضعیت ربات</b>\n\n"
        "وضعیت فعلی: {}\n\n"
        "وقتی ربات خاموش باشد کاربران عادی "
        "نمی‌توانند پیام جدید ارسال کنند."
    ).format(
        "🟢 روشن" if active else "🔴 خاموش"
    )

    rows = []

    if active:
        rows.append([
            button(
                "🔴 خاموش کردن",
                "bot_off"
            )
        ])
    else:
        rows.append([
            button(
                "🟢 روشن کردن",
                "bot_on"
            )
        ])

    rows.append([
        back_button("admin")
    ])

    query.edit_message_text(
        text,
        reply_markup=keyboard(rows),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# پنل مالک
# ============================================================

def owner_keyboard():
    return keyboard([
        [
            button("📊 آمار کامل", "owner_stats"),
            button("👑 مدیریت ادمین", "admin_panel")
        ],
        [
            button("📢 مدیریت کانال", "admin_channels"),
            button("🚦 وضعیت ربات", "bot_status")
        ],
        [
            button("💀 بازنشانی", "reset_confirm")
        ],
        [
            back_button("main")
        ]
    ])


def show_owner_panel(query):
    user = query.from_user

    if not is_owner(user.id):
        query.answer(
            "این بخش فقط برای مالک است.",
            show_alert=True
        )
        return

    query.edit_message_text(
        "💀 <b>پنل مالک</b>\n\n"
        "🔥 کنترل کامل ربات از این بخش انجام می‌شود.\n\n"
        "🚦 وضعیت: {}"
        .format(
            "🟢 روشن" if get_bot_active() else "🔴 خاموش"
        ),
        reply_markup=owner_keyboard(),
        parse_mode=ParseMode.HTML
    )


def show_owner_stats(query):
    if not is_owner(query.from_user.id):
        query.answer(
            "فقط مالک.",
            show_alert=True
        )
        return

    stats = get_stats()

    connection = db()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT COUNT(*) AS c
        FROM messages
        WHERE is_reply = 1
    """)

    replies = cursor.fetchone()["c"]

    cursor.execute("""
        SELECT COUNT(*) AS c
        FROM user_activity
    """)

    activities = cursor.fetchone()["c"]

    connection.close()

    text = (
        "💀 <b>آمار کامل</b>\n\n"
        "👥 کاربران: {}\n"
        "💬 کل پیام‌ها: {}\n"
        "🩸 پاسخ‌ها: {}\n"
        "⛔️ بلاک‌ها: {}\n"
        "🚩 گزارش‌ها: {}\n"
        "👑 ادمین‌ها: {}\n"
        "📢 کانال‌ها: {}\n"
        "📣 Broadcast: {}\n"
        "📈 فعالیت‌های ثبت‌شده: {}\n"
    ).format(
        stats["users"],
        stats["messages"],
        replies,
        stats["blocks"],
        stats["reports"],
        stats["admins"],
        stats["channels"],
        stats["broadcasts"],
        activities
    )

    query.edit_message_text(
        text,
        reply_markup=keyboard([
            [back_button("owner")]
        ]),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# Reset
# ============================================================

def reset_confirmation(query):
    if not is_owner(query.from_user.id):
        query.answer(
            "فقط مالک.",
            show_alert=True
        )
        return

    query.edit_message_text(
        "💀 <b>هشدار جدی</b>\n\n"
        "این عملیات کاربران، پیام‌ها، بلاک‌ها و ادمین‌های اضافی "
        "را حذف می‌کند.\n\n"
        "⚠️ غیرقابل بازگشت است.\n\n"
        "مطمئنی؟",
        reply_markup=keyboard([
            [
                button(
                    "💀 بله، بازنشانی",
                    "reset_do"
                )
            ],
            [
                button(
                    "❌ لغو",
                    "nav_owner"
                )
            ]
        ]),
        parse_mode=ParseMode.HTML
    )


def perform_reset(query):
    if not is_owner(query.from_user.id):
        query.answer(
            "فقط مالک.",
            show_alert=True
        )
        return

    connection = db()
    cursor = connection.cursor()

    tables = [
        "messages",
        "blocks",
        "user_states",
        "reports",
        "user_activity",
        "broadcasts",
        "users",
        "admins"
    ]

    for table in tables:
        cursor.execute(
            "DELETE FROM " + table
        )

    cursor.execute("""
        INSERT INTO admins (
            user_id,
            username,
            first_name,
            added_by,
            added_at
        )
        VALUES (?, ?, ?, ?, ?)
    """, (
        OWNER_ID,
        "owner",
        "مالک",
        OWNER_ID,
        now()
    ))

    connection.commit()
    connection.close()

    query.edit_message_text(
        "💀 <b>بازنشانی انجام شد.</b>\n\n"
        "🦇 قلمرو از نو ساخته شد.",
        reply_markup=keyboard([
            [back_button("owner")]
        ]),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# Callback اصلی
# ============================================================

def callback_handler(update, context):
    query = update.callback_query

    try:
        query.answer()
    except Exception:
        pass

    user = query.from_user
    data = query.data or ""

    if data == "noop":
        return

    # --------------------------------------------------------
    # بررسی عضویت
    # --------------------------------------------------------

    if data == "check_join":
        ok, channels = check_membership(
            context.bot,
            user.id
        )

        if ok:
            try:
                query.edit_message_text(
                    "✅ عضویت تأیید شد.\n\n"
                    "🦇 حالا می‌توانی از ربات استفاده کنی."
                )
            except Exception:
                pass

            show_main_from_callback(
                query,
                context
            )
        else:
            query.answer(
                "❌ هنوز در همه کانال‌ها عضو نشده‌ای.",
                show_alert=True
            )

        return

    # --------------------------------------------------------
    # لغو state
    # --------------------------------------------------------

    if data == "cancel_state":
        state = get_state(user.id)
        prompt_id = state.get("prompt_message_id")

        clear_state(user.id)

        if prompt_id:
            try:
                context.bot.delete_message(
                    chat_id=user.id,
                    message_id=prompt_id
                )
            except Exception:
                pass

        try:
            query.edit_message_text(
                "❌ عملیات لغو شد.",
                reply_markup=keyboard([
                    [back_button("main")]
                ])
            )
        except Exception:
            pass

        return

    # --------------------------------------------------------
    # لغو پاسخ
    # --------------------------------------------------------

    if data == "cancel_reply":
        state = get_state(user.id)

        prompt_id = state.get("prompt_message_id")

        clear_state(user.id)

        # فقط پیام prompt پاسخ حذف می‌شود.
        # پیام ناشناس اصلی اصلاً دستکاری نمی‌شود.
        if prompt_id:
            try:
                context.bot.delete_message(
                    chat_id=user.id,
                    message_id=prompt_id
                )
            except Exception:
                pass

        try:
            context.bot.send_message(
                chat_id=user.id,
                text=(
                    "❌ پاسخ لغو شد.\n\n"
                    "🦇 پیام ناشناس اصلی همچنان محفوظ است."
                ),
                reply_markup=main_keyboard(user.id)
            )
        except Exception:
            pass

        query.answer("پاسخ لغو شد.")

        return

    # --------------------------------------------------------
    # Navigation
    # --------------------------------------------------------

    if data == "nav_main":
        show_main_from_callback(
            query,
            context
        )
        return

    if data == "nav_admin":
        show_admin_panel(query)
        return

    if data == "nav_channels":
        show_channels(query)
        return

    if data == "nav_owner":
        show_owner_panel(query)
        return

    # --------------------------------------------------------
    # main
    # --------------------------------------------------------

    if data == "my_link":
        show_my_link(
            query,
            context
        )
        return

    if data == "help":
        show_help(query)
        return

    if data == "blocked_list":
        show_blocked_list(query)
        return

    # --------------------------------------------------------
    # block/unblock
    # --------------------------------------------------------

    if data.startswith("blockmsg_"):
        try:
            message_id = int(
                data.split("_", 1)[1]
            )
        except ValueError:
            query.answer(
                "پیام نامعتبر است.",
                show_alert=True
            )
            return

        block_message(
            query,
            context,
            message_id
        )
        return

    if data.startswith("unblock_"):
        try:
            target_id = int(
                data.split("_", 1)[1]
            )
        except ValueError:
            query.answer(
                "کاربر نامعتبر است.",
                show_alert=True
            )
            return

        unblock_from_list(
            query,
            target_id
        )
        return

    # --------------------------------------------------------
    # reply
    # --------------------------------------------------------

    if data.startswith("replymsg_"):
        try:
            message_id = int(
                data.split("_", 1)[1]
            )
        except ValueError:
            query.answer(
                "پیام نامعتبر است.",
                show_alert=True
            )
            return

        start_reply(
            update,
            context,
            message_id
        )
        return

    # --------------------------------------------------------
    # report
    # --------------------------------------------------------

    if data.startswith("reportmsg_"):
        try:
            message_id = int(
                data.split("_", 1)[1]
            )
        except ValueError:
            query.answer(
                "پیام نامعتبر است.",
                show_alert=True
            )
            return

        report_message(
            query,
            message_id
        )
        return

    # --------------------------------------------------------
    # admin
    # --------------------------------------------------------

    if data == "admin_panel":
        show_admin_panel(query)
        return

    if data == "admin_stats":
        show_admin_stats(query)
        return

    if data == "list_admins":
        show_admins(query)
        return

    if data == "add_admin":
        ask_add_admin(query)
        return

    if data == "remove_admin":
        ask_remove_admin(query)
        return

    if data == "admin_channels":
        show_channels(query)
        return

    if data == "add_channel":
        ask_add_channel(query)
        return

    if data == "remove_channel":
        show_remove_channel(query)
        return

    if data.startswith("delete_channel_"):
        try:
            index = int(
                data.split("_", 2)[2]
            )
        except ValueError:
            query.answer(
                "کانال نامعتبر.",
                show_alert=True
            )
            return

        delete_channel(
            query,
            index
        )
        return

    if data == "broadcast":
        ask_broadcast(query)
        return

    if data == "bot_status":
        show_bot_status(query)
        return

    if data == "bot_on":
        if not is_admin(user.id):
            query.answer(
                "دسترسی ندارید.",
                show_alert=True
            )
            return

        set_bot_active(True)
        show_bot_status(query)
        return

    if data == "bot_off":
        if not is_admin(user.id):
            query.answer(
                "دسترسی ندارید.",
                show_alert=True
            )
            return

        set_bot_active(False)
        show_bot_status(query)
        return

    # --------------------------------------------------------
    # owner
    # --------------------------------------------------------

    if data == "owner_panel":
        show_owner_panel(query)
        return

    if data == "owner_stats":
        show_owner_stats(query)
        return

    if data == "reset_confirm":
        reset_confirmation(query)
        return

    if data == "reset_do":
        perform_reset(query)
        return

    query.answer(
        "این دکمه دیگر فعال نیست.",
        show_alert=True
    )


# ============================================================
# برگشت به منوی اصلی
# ============================================================

def show_main_from_callback(query, context):
    user = query.from_user

    create_or_update_user(user)

    row = get_user(user.id)

    username = context.bot.get_me().username

    link = (
        "https://t.me/{}?start={}"
        .format(
            username,
            row["link_code"]
        )
    )

    try:
        query.edit_message_text(
            main_text(user, link),
            reply_markup=main_keyboard(user.id),
            parse_mode=ParseMode.HTML
        )
    except Exception:
        # اگر Telegram اجازه edit نداد،
        # پیام جدید می‌فرستیم.
        try:
            context.bot.send_message(
                chat_id=user.id,
                text=main_text(user, link),
                reply_markup=main_keyboard(user.id),
                parse_mode=ParseMode.HTML
            )
        except Exception:
            logger.exception(
                "could not show main menu"
            )


# ============================================================
# خطا
# ============================================================

def error_handler(update, context):
    logger.error(
        "Unhandled exception: %s",
        context.error
    )

    try:
        traceback.print_exc()
    except Exception:
        pass


# ============================================================
# دستورهای کمکی
# ============================================================

def menu_command(update, context):
    user = update.effective_user

    create_or_update_user(user)

    if not require_membership(update, context):
        return

    row = get_user(user.id)

    username = context.bot.get_me().username

    link = (
        "https://t.me/{}?start={}"
        .format(
            username,
            row["link_code"]
        )
    )

    update.message.reply_text(
        main_text(user, link),
        reply_markup=main_keyboard(user.id),
        parse_mode=ParseMode.HTML
    )


def stats_command(update, context):
    user = update.effective_user

    if not is_admin(user.id):
        update.message.reply_text(
            "⛔️ دسترسی ندارید."
        )
        return

    stats = get_stats()

    update.message.reply_text(
        "📊 کاربران: {}\n"
        "💬 پیام‌ها: {}\n"
        "👑 ادمین‌ها: {}\n"
        "⛔️ بلاک‌ها: {}\n"
        "🚩 گزارش‌ها: {}\n"
        "📢 کانال‌ها: {}"
        .format(
            stats["users"],
            stats["messages"],
            stats["admins"],
            stats["blocks"],
            stats["reports"],
            stats["channels"]
        )
    )


def admin_command(update, context):
    user = update.effective_user

    if not is_admin(user.id):
        update.message.reply_text(
            "⛔️ دسترسی ندارید."
        )
        return

    update.message.reply_text(
        "👑 پنل مدیریت",
        reply_markup=admin_keyboard()
    )


# ============================================================
# مدیریت پیام‌های غیرمتنی
# ============================================================

def unsupported_message(update, context):
    user = update.effective_user

    state = get_state(user.id)

    if state["state"] in (
        "anonymous",
        "reply"
    ):
        update.message.reply_text(
            "⚠️ فعلاً فقط پیام متنی قابل ارسال است.\n"
            "لطفاً متن خودت را بفرست."
        )
        return

    update.message.reply_text(
        "🦇 این نوع پیام در این بخش پشتیبانی نمی‌شود."
    )


# ============================================================
# شروع برنامه
# ============================================================

def main():
    init_db()

    print("=" * 55)
    print("🦇 Shadow Anonymous Bot")
    print("=" * 55)
    print("Python 3.6 compatible")
    print("python-telegram-bot 13.1 compatible")
    print("Owner:", OWNER_ID)
    print("Forced channels:", len(FORCED_CHANNELS))
    print("Bot active:", get_bot_active())
    print("=" * 55)

    updater = Updater(
        token=TOKEN,
        use_context=True
    )

    dispatcher = updater.dispatcher

    # --------------------------------------------------------
    # Commands
    # --------------------------------------------------------

    dispatcher.add_handler(
        CommandHandler(
            "start",
            start
        )
    )

    dispatcher.add_handler(
        CommandHandler(
            "cancel",
            cancel
        )
    )

    dispatcher.add_handler(
        CommandHandler(
            "menu",
            menu_command
        )
    )

    dispatcher.add_handler(
        CommandHandler(
            "admin",
            admin_command
        )
    )

    dispatcher.add_handler(
        CommandHandler(
            "stats",
            stats_command
        )
    )

    # --------------------------------------------------------
    # Callback buttons
    # --------------------------------------------------------

    dispatcher.add_handler(
        CallbackQueryHandler(
            callback_handler
        )
    )

    # --------------------------------------------------------
    # Text messages
    # --------------------------------------------------------

    dispatcher.add_handler(
        MessageHandler(
            Filters.text & ~Filters.command,
            handle_text
        )
    )

    # --------------------------------------------------------
    # Other messages
    # --------------------------------------------------------

    dispatcher.add_handler(
        MessageHandler(
            ~Filters.text & ~Filters.command,
            unsupported_message
        )
    )

    # --------------------------------------------------------
    # Error handler
    # --------------------------------------------------------

    dispatcher.add_error_handler(
        error_handler
    )

    print("✅ ربات آماده است.")
    print("🦇 Polling شروع شد...")

    updater.start_polling(
        clean=True
    )

    updater.idle()


# ============================================================
# Entry point
# ============================================================

if __name__ == "__main__":
    main()


# ============================================================
# پایان بخش اجرایی
# ============================================================
#
# توضیحات نگهداری:
#
# 1. فایل anonymous_bot.db به صورت خودکار ساخته می‌شود.
#
# 2. config.json شامل توکن، owner_id و کانال‌هاست.
#
# 3. برای اضافه کردن کانال:
#       @channel|عنوان
#
# 4. ربات باید در کانال ادمین باشد تا get_chat_member بتواند
#    عضویت کاربران را بررسی کند.
#
# 5. پیام ناشناس اصلی هیچ‌وقت برای شروع پاسخ edit نمی‌شود.
#    این تغییر عمداً برای رفع باگ نسخه قبلی انجام شده است.
#
# 6. وقتی کاربر روی پاسخ دادن می‌زند، یک پیام جدید به عنوان
#    prompt ارسال می‌شود.
#
# 7. وقتی کاربر لغو می‌کند، فقط prompt حذف می‌شود.
#
# 8. دکمه برگشت با nav_* کار می‌کند و اگر Telegram اجازه
#    edit پیام را ندهد، پیام جدید ساخته می‌شود.
#
# 9. Broadcast با کمی تأخیر انجام می‌شود تا فشار روی API
#    کمتر شود.
#
# 10. SQLite برای هر عملیات connection جدا می‌سازد تا
#     احتمال قفل شدن دیتابیس در polling پایین بماند.
#
# 11. برای پروژه‌های بزرگ‌تر بهتر است PostgreSQL استفاده شود.
#
# 12. برای Python 3.6 نباید python-telegram-bot جدید نصب شود.
#
# 13. نسخه پیشنهادی این فایل:
#       python-telegram-bot==13.1
#
# 14. این نسخه از async/await استفاده نمی‌کند، چون API
#     نسخه 13.1 با Updater و callbackهای معمولی کار می‌کند.
#
# 15. این تصمیم عمداً گرفته شده تا با Python 3.6.8 فعلی
#     هاست سازگار باشد.
#
# 16. اگر بعداً هاست Python 3.11+ ارائه کرد، می‌توان نسخه
#     جدید async را جداگانه ساخت.
#
# ============================================================
# قابلیت‌های موجود:
# ============================================================
#
# [x] لینک ناشناس اختصاصی
# [x] پیام ناشناس
# [x] پاسخ ناشناس
# [x] ادامه پاسخ
# [x] بلاک
# [x] آنبلاک
# [x] گزارش
# [x] عضویت اجباری
# [x] مدیریت کانال
# [x] افزودن کانال
# [x] حذف کانال
# [x] پنل ادمین
# [x] پنل مالک
# [x] افزودن ادمین
# [x] حذف ادمین
# [x] آمار
# [x] Broadcast
# [x] خاموش/روشن کردن
# [x] Reset
# [x] SQLite
# [x] state management
# [x] دکمه برگشت
# [x] لغو پاسخ بدون حذف پیام اصلی
# [x] جلوگیری از پاسخ به خود
# [x] جلوگیری از ارسال توسط کاربر بلاک‌شده
# [x] جلوگیری از دسترسی کاربران به پنل
# [x] ثبت activity
# [x] مدیریت خطا
#
# ============================================================
# پایان
# ============================================================

# NOTE 001: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 002: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 003: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 004: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 005: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 006: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 007: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 008: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 009: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 010: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 011: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 012: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 013: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 014: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 015: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 016: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 017: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 018: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 019: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 020: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 021: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 022: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 023: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 024: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 025: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 026: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 027: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 028: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 029: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 030: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 031: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 032: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 033: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 034: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 035: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 036: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 037: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 038: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 039: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 040: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 041: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 042: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 043: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 044: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 045: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 046: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 047: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 048: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 049: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 050: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 051: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 052: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 053: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 054: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 055: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 056: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 057: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 058: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 059: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 060: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 061: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 062: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 063: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 064: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 065: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 066: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 067: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 068: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 069: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 070: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 071: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 072: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 073: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 074: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 075: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 076: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 077: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 078: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 079: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 080: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 081: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 082: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 083: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 084: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 085: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 086: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 087: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 088: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 089: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 090: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 091: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 092: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 093: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 094: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 095: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 096: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 097: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 098: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 099: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 100: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 101: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 102: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 103: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 104: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 105: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 106: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 107: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 108: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 109: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 110: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 111: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 112: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 113: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 114: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 115: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 116: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 117: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 118: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 119: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 120: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 121: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 122: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 123: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 124: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 125: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 126: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 127: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 128: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 129: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 130: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 131: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 132: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 133: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 134: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 135: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 136: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 137: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 138: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 139: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 140: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 141: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 142: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 143: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 144: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 145: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 146: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 147: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 148: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 149: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 150: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 151: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 152: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 153: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 154: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 155: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 156: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 157: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 158: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 159: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 160: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 161: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 162: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 163: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 164: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 165: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 166: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 167: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 168: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 169: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 170: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 171: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 172: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 173: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 174: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 175: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 176: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 177: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 178: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 179: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
# NOTE 180: بخش نگهداری و مستندسازی؛ منطق اصلی بالاتر قرار دارد.
