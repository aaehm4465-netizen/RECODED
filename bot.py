
import os
import sqlite3
from datetime import datetime, timedelta, timezone

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    WebAppInfo,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    PreCheckoutQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

TOKEN = os.getenv("BOT_TOKEN")
WEB_URL = "https://magnificent-unicorn-e5b9dd.netlify.app"
DB_PATH = os.path.join(os.path.dirname(__file__), "flooder_stars.db")


def get_db():
    return sqlite3.connect(DB_PATH)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton(
            "🛒 Open Menu",
            web_app=WebAppInfo(url=WEB_URL)
        )]
    ]

    await update.message.reply_text(
        "Welcome to FLOODER STARS ⭐\nClick below to open the store.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def products(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db = get_db()
    rows = db.execute(
        "SELECT id, name, price, duration_days FROM products "
        "WHERE active = 1 ORDER BY id DESC"
    ).fetchall()
    db.close()

    if not rows:
        await update.message.reply_text("No products available.")
        return

    buttons = []
    for product_id, name, price, duration in rows:
        buttons.append([
            InlineKeyboardButton(
                f"Buy {name} — {price} ⭐",
                callback_data=f"buy:{product_id}"
            )
        ])

    await update.message.reply_text(
        "Choose a product:",
        reply_markup=InlineKeyboardMarkup(buttons)
    )


async def buy_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    try:
        product_id = int(query.data.split(":")[1])
    except (ValueError, IndexError):
        await query.message.reply_text("Invalid product.")
        return

    db = get_db()
    product = db.execute(
        "SELECT id, name, description, price, duration_days "
        "FROM products WHERE id = ? AND active = 1",
        (product_id,)
    ).fetchone()
    db.close()

    if not product:
        await query.message.reply_text("Product is unavailable.")
        return

    pid, name, description, price, duration = product

    await context.bot.send_invoice(
        chat_id=query.message.chat_id,
        title=name[:32],
        description=(description or f"Access for {duration} days")[:255],
        payload=f"flooder:{pid}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(name[:32], price)],
    )


async def precheckout(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.pre_checkout_query

    try:
        product_id = int(query.invoice_payload.split(":")[1])
    except (ValueError, IndexError):
        await query.answer(ok=False, error_message="Invalid invoice.")
        return

    db = get_db()
    product = db.execute(
        "SELECT price FROM products WHERE id = ? AND active = 1",
        (product_id,)
    ).fetchone()
    db.close()

    if (
        not product
        or query.currency != "XTR"
        or query.total_amount != product[0]
    ):
        await query.answer(
            ok=False,
            error_message="Product price changed. Please try again."
        )
        return

    await query.answer(ok=True)


async def successful_payment(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    payment = update.message.successful_payment
    user_id = str(update.effective_user.id)

    try:
        product_id = int(payment.invoice_payload.split(":")[1])
    except (ValueError, IndexError):
        await update.message.reply_text(
            "Payment received, but the invoice could not be verified. Contact support."
        )
        return

    if payment.currency != "XTR":
        await update.message.reply_text("Payment currency could not be verified.")
        return

    db = get_db()
    cursor = db.cursor()

    try:
        cursor.execute("BEGIN IMMEDIATE")

        product = cursor.execute(
            "SELECT price, duration_days FROM products "
            "WHERE id = ? AND active = 1",
            (product_id,)
        ).fetchone()

        if not product or payment.total_amount != product[0]:
            db.rollback()
            await update.message.reply_text(
                "Payment received, but product verification failed. Contact support."
            )
            return

        cursor.execute(
            """
            INSERT INTO payments
            (telegram_payment_charge_id, telegram_id, product_id, amount, currency)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                payment.telegram_payment_charge_id,
                user_id,
                product_id,
                payment.total_amount,
                payment.currency,
            )
        )

        now = datetime.now(timezone.utc)
        current = cursor.execute(
            """
            SELECT end_date FROM subscriptions
            WHERE telegram_id = ? AND product_id = ? AND active = 1
            ORDER BY end_date DESC LIMIT 1
            """,
            (user_id, product_id)
        ).fetchone()

        if current:
            old_end = datetime.fromisoformat(
                current[0].replace("Z", "+00:00")
            )
            start_date = max(now, old_end)
        else:
            start_date = now

        end_date = start_date + timedelta(days=product[1])

        cursor.execute(
            """
            INSERT INTO subscriptions
            (telegram_id, product_id, start_date, end_date, active)
            VALUES (?, ?, ?, ?, 1)
            """,
            (
                user_id,
                product_id,
                start_date.isoformat(),
                end_date.isoformat(),
            )
        )

        cursor.execute(
            """
            INSERT INTO transactions
            (telegram_id, amount, transaction_type)
            VALUES (?, ?, ?)
            """,
            (user_id, payment.total_amount, "telegram_stars")
        )

        db.commit()

    except sqlite3.IntegrityError:
        db.rollback()
        await update.message.reply_text(
            "This payment was already processed."
        )
        return

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

    await update.message.reply_text(
        "Payment successful! ⭐\n"
        f"Your subscription is active for {product[1]} days.\n"
        f"Ends: {end_date.strftime('%Y-%m-%d %H:%M UTC')}"
    )


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is not set")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stars", start))
    app.add_handler(CallbackQueryHandler(buy_product, pattern=r"^buy:"))
    app.add_handler(PreCheckoutQueryHandler(precheckout))
    app.add_handler(
        MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment)
    )

    print("FLOODER STARS bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()

