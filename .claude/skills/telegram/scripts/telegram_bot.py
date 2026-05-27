from __future__ import annotations

"""Telegram update routing. dash:* callbacks routed BEFORE the Claude reply
fallback so dashboard actions take priority."""

import json
import os
from pathlib import Path
from typing import Any, Dict, List

import _bootstrap  # noqa: F401
import yaml

import telegram_send
import dash_router
import message_db


REFERENCES_DIR = Path(__file__).resolve().parent.parent / "references"


def _allow_list() -> Dict[str, List[int]]:
    cfg = REFERENCES_DIR / "messaging.yaml"
    if not cfg.exists():
        return {"allowed_user_ids": [], "allowed_chat_ids": []}
    try:
        data = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
    except Exception:
        data = {}
    return {
        "allowed_user_ids": list(data.get("allowed_user_ids") or []),
        "allowed_chat_ids": list(data.get("allowed_chat_ids") or []),
    }


def _is_allowed(message: Dict[str, Any]) -> bool:
    allow = _allow_list()
    chat = (message.get("chat") or {}).get("id")
    user = (message.get("from") or {}).get("id")
    if allow["allowed_user_ids"] and user not in allow["allowed_user_ids"]:
        return False
    if allow["allowed_chat_ids"] and chat not in allow["allowed_chat_ids"]:
        return False
    return True


def process_message(message: Dict[str, Any]) -> None:
    if not _is_allowed(message):
        return
    chat_id = str(message.get("chat", {}).get("id") or "")
    text = (message.get("text") or "").strip()
    if not chat_id or not text:
        return
    message_db.log_message("telegram", chat_id, "in", text, str(message.get("message_id") or ""))
    # V1: echo a simple acknowledgement. Wiring to Claude would happen here in a
    # future iteration; the dashboard primarily needs outbound + button replies.
    telegram_send.send_message(
        f"Received: {text[:140]}\n\nUse the dashboard at {os.environ.get('DASHBOARD_URL','http://127.0.0.1:8765')} for actions.",
        chat_id=chat_id,
    )


def process_callback_query(cb: Dict[str, Any]) -> None:
    cb_id = cb.get("id")
    data = cb.get("data") or ""
    msg = cb.get("message") or {}
    chat_id = str(msg.get("chat", {}).get("id") or "")
    user_id = (cb.get("from") or {}).get("id")

    allow = _allow_list()
    if allow["allowed_user_ids"] and user_id not in allow["allowed_user_ids"]:
        if cb_id:
            telegram_send.answer_callback(cb_id, "Unauthorized")
        return

    # dash:* must be routed before any Claude fallback
    if data.startswith("dash:"):
        reply = dash_router.route(data, chat_id)
        if cb_id:
            telegram_send.answer_callback(cb_id, reply or "ok")
        return

    if cb_id:
        telegram_send.answer_callback(cb_id, "Unhandled callback")


def process_update(update: Dict[str, Any]) -> None:
    if "callback_query" in update:
        process_callback_query(update["callback_query"])
    elif "message" in update:
        process_message(update["message"])
