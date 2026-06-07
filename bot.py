"""
ZoroMail Telegram Bot
=====================
A temporary-email bot powered by the ZoroMail API, with a clean inline-button UI.

Run:
    python bot.py
"""
from __future__ import annotations

import html
import logging
import re

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import config
import storage
from zoromail_api import MessageDetail, ZoroMailClient, ZoroMailError

logging.basicConfig(
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("zoromail.bot")

api = ZoroMailClient()

# --- UI building blocks -----------------------------------------------------

BRAND = "📬 <b>ZoroMail</b>"
DIV = "━━━━━━━━━━━━━━━━━━━━"


def main_menu(has_email: bool) -> InlineKeyboardMarkup:
    rows = []
    if has_email:
        rows.append([
            InlineKeyboardButton("📥 Cek Inbox", callback_data="inbox"),
            InlineKeyboardButton("🔄 Refresh", callback_data="inbox"),
        ])
        rows.append([
            InlineKeyboardButton("📋 Salin Alamat", callback_data="copy"),
            InlineKeyboardButton("♻️ Email Baru", callback_data="new"),
        ])
        rows.append([
            InlineKeyboardButton("🗑 Hapus Email", callback_data="delete"),
        ])
    else:
        rows.append([
            InlineKeyboardButton("✨ Buat Email Sementara", callback_data="new"),
        ])
    rows.append([
        InlineKeyboardButton("🕘 Riwayat", callback_data="history"),
        InlineKeyboardButton("❓ Bantuan", callback_data="help"),
    ])
    return InlineKeyboardMarkup(rows)


def back_menu(extra: list[list[InlineKeyboardButton]] | None = None) -> InlineKeyboardMarkup:
    rows = list(extra or [])
    rows.append([InlineKeyboardButton("⬅️ Menu Utama", callback_data="menu")])
    return InlineKeyboardMarkup(rows)


def esc(text: str) -> str:
    return html.escape(text or "")


def welcome_text(email: str | None) -> str:
    if email:
        return (
            f"{BRAND}\n{DIV}\n"
            f"📧 Email aktif kamu:\n<code>{esc(email)}</code>\n\n"
            f"Tap alamat di atas untuk menyalin, lalu pakai untuk daftar di "
            f"situs apa pun. Pesan masuk akan muncul di <b>Inbox</b>.\n{DIV}\n"
            f"Pilih menu di bawah 👇"
        )
    return (
        f"{BRAND}\n{DIV}\n"
        f"Selamat datang! Bot ini memberi kamu <b>email sementara</b> "
        f"gratis untuk menerima pesan tanpa membongkar email pribadimu.\n\n"
        f"Tekan tombol di bawah untuk membuat email pertamamu 👇\n{DIV}"
    )


# --- Helpers ----------------------------------------------------------------

async def _safe_edit(query, text: str, markup: InlineKeyboardMarkup) -> None:
    """Edit a message, ignoring 'not modified' errors."""
    try:
        await query.edit_message_text(
            text, reply_markup=markup, parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
    except Exception as exc:  # noqa: BLE001
        if "not modified" not in str(exc).lower():
            log.warning("edit failed: %s", exc)


def _strip_html(raw: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "", raw)
    text = re.sub(r"(?is)<br\s*/?>", "\n", text)
    text = re.sub(r"(?is)</p>", "\n\n", text)
    text = re.sub(r"(?is)<.*?>", "", text)
    text = html.unescape(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _format_detail(d: MessageDetail) -> str:
    body = d.body_text.strip() or _strip_html(d.body_html)
    if not body:
        body = "(pesan tidak memiliki isi teks)"
    if len(body) > 3500:
        body = body[:3500] + "\n\n… (dipotong)"
    att = ""
    if d.attachments:
        files = "\n".join(f"  • {esc(a)}" for a in d.attachments)
        att = f"\n📎 <b>Lampiran:</b>\n{files}\n"
    date = f"🕒 {esc(d.date)}\n" if d.date else ""
    return (
        f"✉️ <b>{esc(d.subject)}</b>\n{DIV}\n"
        f"👤 <b>Dari:</b> {esc(d.sender)}\n{date}{att}{DIV}\n\n"
        f"{esc(body)}"
    )


# --- Command handlers -------------------------------------------------------

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    email = storage.get_email(user_id)
    await update.message.reply_text(
        welcome_text(email),
        reply_markup=main_menu(bool(email)),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        help_text(), parse_mode=ParseMode.HTML, reply_markup=back_menu()
    )


async def cmd_new(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await _create_and_show(update.effective_user.id, send=update.message.reply_text)


async def cmd_inbox(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    email = storage.get_email(update.effective_user.id)
    if not email:
        await update.message.reply_text(
            "Kamu belum punya email. Tekan <b>Buat Email</b> dulu ya.",
            parse_mode=ParseMode.HTML, reply_markup=main_menu(False),
        )
        return
    text, markup = await _build_inbox(email)
    await update.message.reply_text(
        text, parse_mode=ParseMode.HTML, reply_markup=markup,
        disable_web_page_preview=True,
    )


def help_text() -> str:
    return (
        f"{BRAND} — <b>Bantuan</b>\n{DIV}\n"
        "✨ <b>/new</b> — buat email sementara baru\n"
        "📥 <b>/inbox</b> — lihat pesan masuk\n"
        "🏠 <b>/start</b> — buka menu utama\n"
        "❓ <b>/help</b> — tampilkan bantuan ini\n"
        f"{DIV}\n"
        "Tips: tap alamat email (yang tampil sebagai <code>kode</code>) "
        "untuk menyalinnya secara instan."
    )


# --- Core flows -------------------------------------------------------------

async def _create_and_show(user_id: int, *, send) -> None:
    try:
        email = await api.create_email()
    except ZoroMailError as exc:
        await send(f"⚠️ {esc(str(exc))}", parse_mode=ParseMode.HTML)
        return
    storage.set_email(user_id, email)
    await send(
        welcome_text(email),
        reply_markup=main_menu(True),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def _build_inbox(email: str):
    try:
        messages = await api.get_messages(email)
    except ZoroMailError as exc:
        return (f"⚠️ {esc(str(exc))}", back_menu())

    header = (
        f"📥 <b>Inbox</b>\n{DIV}\n"
        f"📧 <code>{esc(email)}</code>\n{DIV}\n"
    )
    if not messages:
        body = (
            "📭 Belum ada pesan masuk.\n\n"
            "Gunakan alamat di atas untuk mendaftar, lalu tekan "
            "<b>Refresh</b> beberapa saat kemudian."
        )
        return (header + body, back_menu([
            [InlineKeyboardButton("🔄 Refresh", callback_data="inbox")],
        ]))

    lines = [f"Total <b>{len(messages)}</b> pesan:\n"]
    rows: list[list[InlineKeyboardButton]] = []
    for i, m in enumerate(messages[:10], start=1):
        mark = "•" if m.seen else "🔵"
        lines.append(
            f"{mark} <b>{i}.</b> {esc(m.subject)}\n"
            f"      ↳ <i>{esc(m.sender)}</i>"
        )
        label = f"{i}. {m.subject[:28]}" if m.subject else f"Pesan {i}"
        rows.append([InlineKeyboardButton(
            f"📨 {label}", callback_data=f"read|{m.id}"
        )])
    rows.append([InlineKeyboardButton("🔄 Refresh", callback_data="inbox")])
    return (header + "\n".join(lines), back_menu(rows))


# --- Callback (button) handler ---------------------------------------------

async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user_id = query.from_user.id
    data = query.data or ""
    await query.answer()

    if data == "menu":
        email = storage.get_email(user_id)
        await _safe_edit(query, welcome_text(email), main_menu(bool(email)))
        return

    if data == "help":
        await _safe_edit(query, help_text(), back_menu())
        return

    if data == "new":
        await _safe_edit(query, "⏳ Membuat email baru…", back_menu())
        try:
            email = await api.create_email()
        except ZoroMailError as exc:
            await _safe_edit(query, f"⚠️ {esc(str(exc))}", back_menu())
            return
        storage.set_email(user_id, email)
        await _safe_edit(query, welcome_text(email), main_menu(True))
        return

    if data == "copy":
        email = storage.get_email(user_id)
        if email:
            await query.answer("Alamat ada di pesan, tap untuk menyalin.", show_alert=False)
            await ctx.bot.send_message(
                chat_id=query.message.chat_id,
                text=f"<code>{esc(email)}</code>",
                parse_mode=ParseMode.HTML,
            )
        return

    if data == "inbox":
        email = storage.get_email(user_id)
        if not email:
            await _safe_edit(query, welcome_text(None), main_menu(False))
            return
        await _safe_edit(query, "⏳ Memuat inbox…", back_menu())
        text, markup = await _build_inbox(email)
        await _safe_edit(query, text, markup)
        return

    if data == "delete":
        email = storage.get_email(user_id)
        if email:
            await api.delete_email(email)
            storage.clear_email(user_id)
        await _safe_edit(
            query,
            "🗑 Email telah dihapus.\n\nBuat yang baru kapan saja.",
            main_menu(False),
        )
        return

    if data == "history":
        items = storage.recent_history(user_id)
        if not items:
            await _safe_edit(query, "🕘 Belum ada riwayat email.", back_menu())
            return
        lines = "\n".join(f"  • <code>{esc(e)}</code>" for e in items)
        await _safe_edit(
            query,
            f"🕘 <b>Email terakhir kamu</b>\n{DIV}\n{lines}",
            back_menu(),
        )
        return

    if data.startswith("read|"):
        message_id = data.split("|", 1)[1]
        email = storage.get_email(user_id)
        if not email:
            await _safe_edit(query, welcome_text(None), main_menu(False))
            return
        await _safe_edit(query, "⏳ Membuka pesan…", back_menu())
        try:
            detail = await api.get_message(email, message_id)
        except ZoroMailError as exc:
            await _safe_edit(query, f"⚠️ {esc(str(exc))}", back_menu())
            return
        await _safe_edit(
            query,
            _format_detail(detail),
            back_menu([[InlineKeyboardButton("⬅️ Kembali ke Inbox", callback_data="inbox")]]),
        )
        return


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Any plain text just opens the menu."""
    email = storage.get_email(update.effective_user.id)
    await update.message.reply_text(
        welcome_text(email),
        reply_markup=main_menu(bool(email)),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Unhandled error", exc_info=ctx.error)


# --- Entry point ------------------------------------------------------------

def main() -> None:
    config.validate()
    storage.init_db()

    app = Application.builder().token(config.BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("new", cmd_new))
    app.add_handler(CommandHandler("inbox", cmd_inbox))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_error_handler(on_error)

    log.info("ZoroMail bot is starting (polling)…")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
