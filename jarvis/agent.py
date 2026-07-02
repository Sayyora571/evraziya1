"""
JARVIS — macOS remote control via Telegram.
Long-polling bot. Only the configured ALLOWED_USER_ID can interact.
"""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path

from telegram import Update, Bot
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

from config import TELEGRAM_BOT_TOKEN, ALLOWED_USER_ID
from groq_client import run_tool_loop, continue_after_tool_results, TOOLS
from tools.shell import run_shell, is_dangerous
from tools.screen import take_screenshot, print_permission_instructions as screen_perms
from tools.files import read_file, list_dir, move_file, copy_file, delete_file, download_url, save_telegram_file
from tools.apps import open_app, quit_app, set_volume, media_control, print_permission_instructions as app_perms

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("jarvis")

# Per-user conversation history (keyed by user_id)
conversation_history: dict[int, list] = {}

# Pending dangerous-command confirmations: user_id -> {"command": str, "type": "shell"|"delete", "arg": str}
pending_confirm: dict[int, dict] = {}

# Pending file-save requests: user_id -> dest_path
pending_file_save: dict[int, str] = {}


def auth_check(update: Update) -> bool:
    uid = update.effective_user.id
    if uid != ALLOWED_USER_ID:
        logger.warning("Rejected unauthorized user %s (%s)", uid, update.effective_user.username)
        return False
    return True


async def execute_tool(tool_name: str, args: dict, bot: Bot, chat_id: int) -> str:
    """Execute a tool call and return a string result for the LLM."""

    if tool_name == "run_shell":
        command = args["command"]
        if is_dangerous(command):
            pending_confirm[chat_id] = {"type": "shell", "command": command}
            await bot.send_message(
                chat_id=chat_id,
                text=f"⚠️ *Dangerous command detected:*\n```\n{command}\n```\nReply `YES` to execute, anything else to cancel.",
                parse_mode=ParseMode.MARKDOWN,
            )
            return "AWAITING_CONFIRMATION"
        result = run_shell(command)
        output = result["output"]
        if result["truncated"]:
            output += "\n... (output truncated)"
        return f"exit_code={result['exit_code']}\n{output}"

    elif tool_name == "take_screenshot":
        display = args.get("display")
        region = args.get("region")
        result = take_screenshot(display=display, region=region)
        if result["error"]:
            return f"Screenshot failed: {result['error']}"
        # Send photo directly; return a note for the LLM
        await bot.send_photo(chat_id=chat_id, photo=open(result["path"], "rb"), caption="Screenshot")
        return "Screenshot sent."

    elif tool_name == "read_file":
        result = read_file(args["path"])
        if result["error"]:
            return f"Error: {result['error']}"
        path = result["path"]
        await bot.send_document(chat_id=chat_id, document=open(path, "rb"), filename=os.path.basename(path))
        return f"File '{path}' sent as document."

    elif tool_name == "list_dir":
        result = list_dir(args["path"])
        if result["error"]:
            return f"Error: {result['error']}"
        return result["listing"]

    elif tool_name == "move_file":
        result = move_file(args["src"], args["dst"])
        return "Moved successfully." if result["success"] else f"Error: {result['error']}"

    elif tool_name == "copy_file":
        result = copy_file(args["src"], args["dst"])
        return "Copied successfully." if result["success"] else f"Error: {result['error']}"

    elif tool_name == "delete_file":
        path = args["path"]
        pending_confirm[chat_id] = {"type": "delete", "path": path}
        await bot.send_message(
            chat_id=chat_id,
            text=f"⚠️ *Delete confirmation required:*\n`{path}`\nReply `YES` to delete permanently, anything else to cancel.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return "AWAITING_CONFIRMATION"

    elif tool_name == "download_url":
        result = download_url(args["url"], args["dest"])
        if result["success"]:
            return f"Downloaded to {result['path']}."
        return f"Download failed: {result['error']}"

    elif tool_name == "open_app":
        result = open_app(args["app_name"])
        return "App opened." if result["success"] else f"Error: {result['error']}"

    elif tool_name == "quit_app":
        result = quit_app(args["app_name"])
        return "App quit." if result["success"] else f"Error: {result['error']}"

    elif tool_name == "set_volume":
        result = set_volume(int(args["level"]))
        return f"Volume set to {args['level']}." if result["success"] else f"Error: {result['error']}"

    elif tool_name == "media_control":
        result = media_control(args["action"])
        return f"Media {args['action']} executed." if result["success"] else f"Error: {result['error']}"

    else:
        return f"Unknown tool: {tool_name}"


async def handle_tool_loop(bot: Bot, chat_id: int, user_id: int, user_text: str):
    """Run full Groq tool-calling loop for a user message."""
    history = conversation_history.setdefault(user_id, [])
    history.append({"role": "user", "content": user_text})

    # Trim history to last 20 turns to avoid token overflow
    if len(history) > 20:
        history[:] = history[-20:]

    reply_text, result = run_tool_loop(history)

    # If result is a plain list, it's updated history with a text-only reply
    if isinstance(result, list):
        conversation_history[user_id] = result
        if reply_text:
            await bot.send_message(chat_id=chat_id, text=reply_text)
        return

    # result is a tuple: (base_history, tool_calls, msgs_with_assistant)
    base_history, tool_calls, msgs = result

    # Execute each tool call
    tool_results = []
    awaiting_confirm = False

    for tc in tool_calls:
        fn_name = tc.function.name
        try:
            fn_args = json.loads(tc.function.arguments)
        except Exception:
            fn_args = {}

        logger.info("Tool call: %s(%s)", fn_name, fn_args)
        tool_result = await execute_tool(fn_name, fn_args, bot, chat_id)

        if tool_result == "AWAITING_CONFIRMATION":
            awaiting_confirm = True
            # Store context so we can resume after YES
            pending_confirm[chat_id]["groq_state"] = {
                "msgs": msgs,
                "tool_call_id": tc.id,
                "fn_name": fn_name,
                "remaining_tcs": [t for t in tool_calls if t.id != tc.id],
            }
            break

        tool_results.append({"tool_call_id": tc.id, "content": tool_result})

    if awaiting_confirm:
        return

    # Continue the loop with tool results
    final_reply, updated_msgs = continue_after_tool_results(msgs, tool_results)

    # Save condensed history (last user msg + assistant reply only, to keep it simple)
    conversation_history[user_id] = base_history + [
        {"role": "user", "content": user_text},
        {"role": "assistant", "content": final_reply or ""},
    ]

    if final_reply:
        # Send in chunks if long
        for chunk in _split_message(final_reply):
            await bot.send_message(chat_id=chat_id, text=chunk)


def _split_message(text: str, limit: int = 4000) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks = []
    while text:
        chunks.append(text[:limit])
        text = text[limit:]
    return chunks


# ─── Handlers ────────────────────────────────────────────────────────────────

async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not auth_check(update):
        return
    await update.message.reply_text(
        "JARVIS online. I can run shell commands, take screenshots, manage files, and control apps.\n"
        "Just tell me what to do."
    )


async def clear_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not auth_check(update):
        return
    conversation_history.pop(update.effective_user.id, None)
    await update.message.reply_text("Conversation history cleared.")


async def savefile_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Usage: /savefile /path/to/dest — then send the file."""
    if not auth_check(update):
        return
    args = context.args
    if not args:
        await update.message.reply_text("Usage: /savefile /destination/path\nThen send the file.")
        return
    dest = args[0]
    pending_file_save[update.effective_user.id] = dest
    await update.message.reply_text(f"Ready to save. Send the file now (destination: {dest}).")


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not auth_check(update):
        return

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    text = update.message.text.strip()

    # Handle dangerous-command confirmation
    if user_id in pending_confirm:
        pc = pending_confirm.pop(user_id)
        if text.strip().upper() == "YES":
            if pc["type"] == "shell":
                result = run_shell(pc["command"])
                output = result["output"]
                if result.get("truncated"):
                    output += "\n... (output truncated)"
                reply = f"Executed.\nexit_code={result['exit_code']}\n{output}"
            elif pc["type"] == "delete":
                r = delete_file(pc["path"])
                reply = f"Deleted {pc['path']}." if r["success"] else f"Delete failed: {r['error']}"
            else:
                reply = "Unknown pending action."
            await update.message.reply_text(reply)

            # Resume Groq loop if there was state saved
            if "groq_state" in pc:
                gs = pc["groq_state"]
                tool_results = [{"tool_call_id": gs["tool_call_id"], "content": reply}]
                # Handle any remaining tool calls
                for tc in gs.get("remaining_tcs", []):
                    fn_name = tc.function.name
                    try:
                        fn_args = json.loads(tc.function.arguments)
                    except Exception:
                        fn_args = {}
                    tr = await execute_tool(fn_name, fn_args, context.bot, chat_id)
                    tool_results.append({"tool_call_id": tc.id, "content": tr})

                final_reply, _ = continue_after_tool_results(gs["msgs"], tool_results)
                if final_reply:
                    for chunk in _split_message(final_reply):
                        await update.message.reply_text(chunk)
        else:
            await update.message.reply_text("Cancelled.")
        return

    # Normal message — run through Groq tool loop
    await handle_tool_loop(context.bot, chat_id, user_id, text)


async def file_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle incoming files/documents from the user."""
    if not auth_check(update):
        return

    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    if user_id not in pending_file_save:
        await update.message.reply_text(
            "Use /savefile /destination/path first, then send the file."
        )
        return

    dest = pending_file_save.pop(user_id)
    doc = update.message.document or (update.message.photo[-1] if update.message.photo else None)
    if doc is None:
        await update.message.reply_text("No file detected.")
        return

    tg_file = await doc.get_file()
    file_bytes = await tg_file.download_as_bytearray()
    result = save_telegram_file(bytes(file_bytes), dest)
    if result["success"]:
        await update.message.reply_text(f"Saved to {result['path']}.")
    else:
        await update.message.reply_text(f"Save failed: {result['error']}")


# ─── Startup ─────────────────────────────────────────────────────────────────

def print_startup_info():
    print("=" * 60)
    print("JARVIS starting up...")
    print(f"Allowed user ID: {ALLOWED_USER_ID}")
    print()
    screen_perms()
    app_perms()
    print(
        "[JARVIS] Sleep prevention: If not already running under caffeinate,\n"
        "  start with: caffeinate -s python3 agent.py\n"
        "  Or install the launchd plist (see README).\n"
    )
    print("=" * 60)


def main():
    print_startup_info()

    app = (
        Application.builder()
        .token(TELEGRAM_BOT_TOKEN)
        .build()
    )

    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("clear", clear_handler))
    app.add_handler(CommandHandler("savefile", savefile_handler))
    app.add_handler(MessageHandler(filters.Document.ALL | filters.PHOTO, file_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    logger.info("JARVIS polling for updates...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
