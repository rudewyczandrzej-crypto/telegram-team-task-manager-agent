import os
import io
import csv
import logging

from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

from database import init_db, create_task, get_task, list_tasks, update_status, report, clear_all
from ai_service import parse_task, summarize_tasks

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED = os.getenv("ALLOWED_CHAT_IDS", "")
STATUSES = ["open", "in_progress", "done", "cancelled"]


def allowed_ids():
    result = set()
    for item in ALLOWED.split(","):
        item = item.strip()
        if item:
            try:
                result.add(int(item))
            except ValueError:
                pass
    return result


def is_allowed(chat_id):
    ids = allowed_ids()
    return True if not ids else chat_id in ids


async def deny(update):
    if is_allowed(update.effective_chat.id):
        return False
    if update.message:
        await update.message.reply_text("Доступ закритий 🔒")
    elif update.callback_query:
        await update.callback_query.answer("Доступ закритий", show_alert=True)
    return True


def main_keyboard():
    return ReplyKeyboardMarkup(
        [["📋 Tasks", "📊 Report"], ["🤖 Summary", "➕ Help"]],
        resize_keyboard=True,
        input_field_placeholder="Напиши задачу"
    )


def task_buttons(task_id):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("👁 View", callback_data=f"view:{task_id}"),
         InlineKeyboardButton("🔄 In progress", callback_data=f"status:{task_id}:in_progress")],
        [InlineKeyboardButton("✅ Done", callback_data=f"status:{task_id}:done"),
         InlineKeyboardButton("❌ Cancel", callback_data=f"status:{task_id}:cancelled")]
    ])


def short(text, limit=400):
    if not text:
        return "—"
    text = str(text)
    return text if len(text) <= limit else text[:limit] + "..."


def format_task(t):
    return (
        f"Task #{t['id']}\n\n"
        f"Status: {t.get('status') or '—'}\n"
        f"Priority: {t.get('priority') or '—'}\n"
        f"Assignee: {t.get('assignee') or '—'}\n"
        f"Due: {t.get('due_date') or '—'}\n\n"
        f"Title: {t.get('title') or '—'}\n"
        f"Description:\n{short(t.get('description'), 800)}"
    )


def help_text():
    return (
        "AI Team Task Manager Agent ✅\n\n"
        "Напиши задачу природною мовою — бот витягне title, assignee, deadline, priority і збереже її.\n\n"
        "Команди:\n"
        "/task text — створити задачу\n"
        "/tasks — список задач\n"
        "/open — відкриті задачі\n"
        "/taskview ID — деталі задачі\n"
        "/status ID status — змінити статус\n"
        "/summary — AI summary по задачах\n"
        "/report — статистика\n"
        "/export — CSV\n"
        "/clear — очистити\n"
        "/myid — chat_id\n\n"
        "Приклад:\n"
        "Андрій має підготувати звіт для клієнта до пʼятниці, пріоритет високий"
    )


async def start(update, context):
    if await deny(update):
        return
    await update.message.reply_text("Привіт! Це AI Team Task Manager.\n\n" + help_text(), reply_markup=main_keyboard())


async def help_command(update, context):
    if await deny(update):
        return
    await update.message.reply_text(help_text(), reply_markup=main_keyboard())


async def myid(update, context):
    await update.message.reply_text(f"Твій chat_id:\n{update.effective_chat.id}")


async def process_task(update, text):
    parsed = parse_task(text)
    if parsed.get("intent") != "create_task":
        await update.effective_message.reply_text("Не бачу задачі в повідомленні.")
        return
    task_id = create_task(update.effective_chat.id, parsed, text)
    task = get_task(task_id, update.effective_chat.id)
    await update.effective_message.reply_text("Task created ✅\n\n" + format_task(task), reply_markup=task_buttons(task_id))


async def task_command(update, context):
    if await deny(update):
        return
    if not context.args:
        await update.message.reply_text("Формат: /task text")
        return
    await process_task(update, " ".join(context.args))


async def tasks_command(update, context):
    if await deny(update):
        return
    status = context.args[0] if context.args else None
    rows = list_tasks(update.effective_chat.id, status=status)
    if not rows:
        await update.message.reply_text("Задач поки немає.")
        return
    lines = ["Tasks 📋\n"]
    for t in rows:
        lines.append(f"{t['id']}. {t.get('status')} | {t.get('priority')} | {t.get('assignee') or '—'} | {t.get('due_date') or '—'}\n   {t.get('title')}")
    await update.message.reply_text("\n\n".join(lines))


async def open_command(update, context):
    if await deny(update):
        return
    class C:
        args = ["open"]
    await tasks_command(update, C())


async def taskview_command(update, context):
    if await deny(update):
        return
    if not context.args:
        await update.message.reply_text("Формат: /taskview ID")
        return
    try:
        task_id = int(context.args[0])
        t = get_task(task_id, update.effective_chat.id)
        if not t:
            await update.message.reply_text("Задачу не знайдено.")
            return
        await update.message.reply_text(format_task(t), reply_markup=task_buttons(task_id))
    except ValueError:
        await update.message.reply_text("ID має бути числом.")


async def status_command(update, context):
    if await deny(update):
        return
    if len(context.args) < 2:
        await update.message.reply_text("Формат: /status ID status")
        return
    try:
        task_id = int(context.args[0])
        status = context.args[1]
        if status not in STATUSES:
            await update.message.reply_text("Доступні: " + ", ".join(STATUSES))
            return
        ok = update_status(task_id, update.effective_chat.id, status)
        await update.message.reply_text("Статус оновлено ✅" if ok else "Задачу не знайдено.")
    except ValueError:
        await update.message.reply_text("ID має бути числом.")


async def summary_command(update, context):
    if await deny(update):
        return
    tasks = list_tasks(update.effective_chat.id, limit=100)
    if not tasks:
        await update.message.reply_text("Задач поки немає.")
        return
    text = summarize_tasks(tasks)
    await update.message.reply_text("AI task summary 🤖\n\n" + text)


async def report_command(update, context):
    if await deny(update):
        return
    data = report(update.effective_chat.id)
    lines = ["Task report 📊\n", "By status:"]
    for row in data["by_status"]:
        lines.append(f"- {row['status']}: {row['count']}")
    lines.append("\nBy assignee:")
    for row in data["by_assignee"]:
        lines.append(f"- {row['assignee'] or 'unassigned'}: {row['count']}")
    await update.message.reply_text("\n".join(lines))


async def export_command(update, context):
    if await deny(update):
        return
    rows = list_tasks(update.effective_chat.id, limit=1000)
    if not rows:
        await update.message.reply_text("Немає задач для export.")
        return
    output = io.StringIO()
    fields = ["id","status","priority","assignee","due_date","title","description","source_message","created_at","updated_at"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({f: row.get(f) for f in fields})
    bio = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    bio.name = "tasks.csv"
    await update.message.reply_document(InputFile(bio, filename="tasks.csv"), caption="Export готовий ✅")


async def clear_command(update, context):
    if await deny(update):
        return
    clear_all(update.effective_chat.id)
    await update.message.reply_text("Очищено ✅")


async def handle_keyboard(update):
    text = update.message.text
    class C:
        args = []
    if text == "📋 Tasks":
        await tasks_command(update, C())
        return True
    if text == "📊 Report":
        await report_command(update, C())
        return True
    if text == "🤖 Summary":
        await summary_command(update, C())
        return True
    if text == "➕ Help":
        await update.message.reply_text(help_text(), reply_markup=main_keyboard())
        return True
    return False


async def handle_message(update, context):
    if await deny(update):
        return
    if await handle_keyboard(update):
        return
    await process_task(update, update.message.text)


async def button_handler(update, context):
    q = update.callback_query
    if not q:
        return
    await q.answer()
    if not is_allowed(q.message.chat_id):
        await q.message.reply_text("Доступ закритий 🔒")
        return
    try:
        parts = q.data.split(":")
        action = parts[0]
        task_id = int(parts[1])
        if action == "view":
            t = get_task(task_id, q.message.chat_id)
            await q.message.reply_text(format_task(t), reply_markup=task_buttons(task_id))
        elif action == "status":
            status = parts[2]
            update_status(task_id, q.message.chat_id, status)
            await q.message.reply_text(f"Task {task_id} status → {status} ✅")
    except Exception as e:
        await q.message.reply_text(f"Помилка: {type(e).__name__}: {e}")


def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN не знайдено")
    init_db()
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(CommandHandler("task", task_command))
    app.add_handler(CommandHandler("tasks", tasks_command))
    app.add_handler(CommandHandler("open", open_command))
    app.add_handler(CommandHandler("taskview", taskview_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("summary", summary_command))
    app.add_handler(CommandHandler("report", report_command))
    app.add_handler(CommandHandler("export", export_command))
    app.add_handler(CommandHandler("clear", clear_command))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("Team Task Manager Agent is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
