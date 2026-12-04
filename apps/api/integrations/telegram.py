import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import structlog

from core.config import get_settings

logger = structlog.get_logger()

# In-memory short-lived link codes: code -> (user_id, expires_at)
_LINK_CODES: dict[str, tuple[str, datetime]] = {}
_TG_APP = None


def generate_link_code(user_id: str) -> str:
    code = secrets.token_hex(4).upper()
    _LINK_CODES[code] = (user_id, datetime.now(timezone.utc) + timedelta(minutes=15))
    return code


def consume_link_code(code: str) -> str | None:
    item = _LINK_CODES.pop(code.strip().upper(), None)
    if not item:
        return None
    user_id, expires_at = item
    if datetime.now(timezone.utc) > expires_at:
        return None
    return user_id


async def send_telegram_message(
    chat_id: str,
    text: str,
    reply_markup: dict[str, Any] | None = None,
) -> bool:
    settings = get_settings()
    if not settings.TELEGRAM_BOT_TOKEN or not chat_id:
        logger.info("telegram_send_skipped_no_token", chat_id=chat_id)
        return False

    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, json=payload)
        if resp.status_code != 200:
            logger.warning("telegram_send_failed", status=resp.status_code, body=resp.text[:200])
            return False
    return True


def build_approval_keyboard(action_id: str, nonce: str) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "✅ Approve", "callback_data": f"act:{action_id}:approve:{nonce}"},
                {"text": "❌ Cancel", "callback_data": f"act:{action_id}:reject:{nonce}"},
            ]
        ]
    }


def build_claim_keyboard(domain: str) -> dict[str, Any]:
    safe_domain = domain[:40]
    return {
        "inline_keyboard": [
            [
                {"text": "🚩 Mark as fake", "callback_data": f"src:{safe_domain}:fake"},
                {"text": "🚫 Block source", "callback_data": f"src:{safe_domain}:block"},
            ]
        ]
    }


async def start_telegram_bot_if_dev() -> None:
    """
    Run Telegram bot in polling mode locally (ENV=dev) so no ngrok tunnel is needed.
    In prod (ENV=prod), Telegram updates arrive via /api/v1/telegram/webhook.
    """
    global _TG_APP
    settings = get_settings()
    if settings.ENV != "dev" or not settings.TELEGRAM_BOT_TOKEN:
        return

    try:
        import asyncio
        from telegram import Update
        from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

        def _get_linked_user_id(chat_id: int) -> str | None:
            from db.models import Credential
            from db.session import SessionLocal

            db = SessionLocal()
            try:
                cred = (
                    db.query(Credential)
                    .filter(
                        Credential.provider == "telegram",
                        Credential.external_id == str(chat_id),
                        Credential.status == "connected",
                    )
                    .first()
                )
                return cred.user_id if cred else None
            finally:
                db.close()

        async def _launch_prompt_from_telegram(update: Update, prompt_text: str) -> None:
            if not update.message or not update.effective_chat:
                return
            cleaned = (prompt_text or "").strip()
            if not cleaned:
                await update.message.reply_text("Please include a request, e.g. /run List nearby banks")
                return

            user_id = _get_linked_user_id(update.effective_chat.id)
            if not user_id:
                await update.message.reply_text(
                    "Your Telegram chat is not linked to Sarathi yet. Open Connect -> Telegram in the web app and send /start <code>."
                )
                return

            from db.models import Run, new_uuid
            from db.session import SessionLocal
            from routers.runs import _execute_run_task

            run_id = new_uuid()
            db = SessionLocal()
            try:
                db.add(
                    Run(
                        id=run_id,
                        user_id=user_id,
                        trigger="webhook",
                        prompt=cleaned,
                        status="planning",
                        intents_json="[]",
                    )
                )
                db.commit()
            finally:
                db.close()

            await update.message.reply_text("🧭 Steering Sarathi on your request... I'll reply here shortly.")
            asyncio.create_task(_execute_run_task(run_id, user_id, cleaned, "webhook"))

        async def _cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if not update.message or not update.effective_chat:
                return
            args = context.args or []
            if not args:
                await update.message.reply_text(
                    "Welcome to Sarathi! Generate a link code in Connect -> Telegram and send /start <code>."
                )
                return
            user_id = consume_link_code(args[0])
            if not user_id:
                await update.message.reply_text("Invalid or expired link code. Please generate a new one in Sarathi.")
                return
            from db.models import Credential, new_uuid
            from db.session import SessionLocal

            db = SessionLocal()
            try:
                cred = (
                    db.query(Credential)
                    .filter(Credential.user_id == user_id, Credential.provider == "telegram")
                    .first()
                )
                if not cred:
                    cred = Credential(id=new_uuid(), user_id=user_id, provider="telegram")
                    db.add(cred)
                cred.external_id = str(update.effective_chat.id)
                cred.status = "connected"
                db.commit()
            finally:
                db.close()
            await update.message.reply_text("✅ Telegram linked to your Sarathi account.")

        async def _cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if update.message:
                await update.message.reply_text(
                    "Sarathi commands:\n"
                    "/start <code> - Link account\n"
                    "/run <prompt> - Run any Sarathi request (or just send plain text!)\n"
                    "/triage - Summarize unread Gmail\n"
                    "/route <query> - Find nearby places\n"
                    "/status - Check recent runs\n"
                    "/pending - Pending approvals\n"
                    "/help - Show this help"
                )

        async def _cmd_run(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            prompt_text = " ".join(context.args or []).strip()
            await _launch_prompt_from_telegram(update, prompt_text)

        async def _cmd_triage(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            extra = " ".join(context.args or []).strip()
            prompt_text = f"Triage my unread emails{f' ({extra})' if extra else ''}"
            await _launch_prompt_from_telegram(update, prompt_text)

        async def _cmd_route(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            query = " ".join(context.args or []).strip()
            if not query:
                if update.message:
                    await update.message.reply_text("Usage: /route <place or query>, e.g. /route nearby banks")
                return
            await _launch_prompt_from_telegram(update, f"Find {query}")

        async def _cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if not update.message or not update.effective_chat:
                return
            user_id = _get_linked_user_id(update.effective_chat.id)
            if not user_id:
                await update.message.reply_text("Chat not linked. Open Connect -> Telegram and send /start <code>.")
                return
            from db.models import Run
            from db.session import SessionLocal

            db = SessionLocal()
            try:
                runs = (
                    db.query(Run)
                    .filter(Run.user_id == user_id)
                    .order_by(Run.started_at.desc())
                    .limit(5)
                    .all()
                )
            finally:
                db.close()

            if not runs:
                await update.message.reply_text("No runs recorded yet.")
                return
            lines = ["Recent Sarathi runs:"]
            for r in runs:
                lines.append(f"• [{r.status}] {(r.prompt or '')[:60]}")
            await update.message.reply_text("\n".join(lines))

        async def _cmd_pending(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if not update.message or not update.effective_chat:
                return
            user_id = _get_linked_user_id(update.effective_chat.id)
            if not user_id:
                await update.message.reply_text("Chat not linked. Open Connect -> Telegram and send /start <code>.")
                return
            from db.models import PendingAction, Run
            from db.session import SessionLocal

            db = SessionLocal()
            try:
                rows = (
                    db.query(PendingAction)
                    .join(Run, PendingAction.run_id == Run.id)
                    .filter(Run.user_id == user_id, PendingAction.status == "pending")
                    .order_by(PendingAction.created_at.desc())
                    .limit(5)
                    .all()
                )
            finally:
                db.close()

            if not rows:
                await update.message.reply_text("No pending approvals right now.")
                return
            lines = [f"Pending approvals ({len(rows)}):"]
            for p in rows:
                lines.append(f"• [{p.action_type}] {p.title}")
            await update.message.reply_text("\n".join(lines))

        async def _on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            if not update.message or not update.message.text:
                return
            await _launch_prompt_from_telegram(update, update.message.text)

        async def _on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            query = update.callback_query
            if not query or not query.data:
                return
            await query.answer()
            parts = query.data.split(":")
            if len(parts) == 4 and parts[0] == "act":
                _, action_id, decision, nonce = parts
                from routers.approvals import process_approval_decision

                ok, msg = await process_approval_decision(
                    action_id=action_id,
                    decision=decision,
                    nonce=nonce,
                    decided_via="telegram",
                )
                await query.edit_message_text(text=f"{query.message.text if query.message else ''}\n\n{msg}")

        _TG_APP = Application.builder().token(settings.TELEGRAM_BOT_TOKEN).build()
        _TG_APP.add_handler(CommandHandler("start", _cmd_start))
        _TG_APP.add_handler(CommandHandler("help", _cmd_help))
        _TG_APP.add_handler(CommandHandler("run", _cmd_run))
        _TG_APP.add_handler(CommandHandler("triage", _cmd_triage))
        _TG_APP.add_handler(CommandHandler("route", _cmd_route))
        _TG_APP.add_handler(CommandHandler("status", _cmd_status))
        _TG_APP.add_handler(CommandHandler("pending", _cmd_pending))
        _TG_APP.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, _on_text))
        _TG_APP.add_handler(CallbackQueryHandler(_on_callback))
        await _TG_APP.initialize()
        await _TG_APP.start()
        if _TG_APP.updater:
            await _TG_APP.updater.start_polling(drop_pending_updates=True)
        logger.info("telegram_polling_started")
    except Exception as exc:
        logger.warning("telegram_polling_failed_to_start", error=str(exc))


async def stop_telegram_bot() -> None:
    global _TG_APP
    if _TG_APP is not None:
        try:
            if _TG_APP.updater and _TG_APP.updater.running:
                await _TG_APP.updater.stop()
            await _TG_APP.stop()
            await _TG_APP.shutdown()
        except Exception:
            pass
        _TG_APP = None
