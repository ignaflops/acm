from __future__ import annotations

"""Reusable Telegram outbound. Used by notifier + handler."""

import os
from typing import Any, Dict, List, Optional, Tuple

import _bootstrap  # noqa: F401
import requests


API_BASE = "https://api.telegram.org/bot"


def _token() -> Optional[str]:
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    return tok if tok and tok.strip() else None


def _chat_id() -> Optional[str]:
    cid = os.environ.get("TELEGRAM_DASH_CHAT_ID")
    return cid if cid and cid.strip() else None


def send_message(text: str, chat_id: Optional[str] = None,
                 buttons: Optional[List[List[Tuple[str, str]]]] = None,
                 disable_notification: bool = False) -> Dict[str, Any]:
    """Plain-text only — no parse_mode (intentional: prevents broken markdown in DB content)."""
    token = _token()
    if not token:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN not set"}
    target = chat_id or _chat_id()
    if not target:
        return {"ok": False, "error": "TELEGRAM_DASH_CHAT_ID not set"}
    payload: Dict[str, Any] = {
        "chat_id": target,
        "text": text[:4000],
        "disable_notification": disable_notification,
    }
    if buttons:
        payload["reply_markup"] = {
            "inline_keyboard": [
                [{"text": label, "callback_data": data} for label, data in row]
                for row in buttons
            ],
        }
    try:
        resp = requests.post(f"{API_BASE}{token}/sendMessage", json=payload, timeout=10)
        return resp.json()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def answer_callback(callback_query_id: str, text: str = "", show_alert: bool = False) -> Dict[str, Any]:
    token = _token()
    if not token:
        return {"ok": False, "error": "no token"}
    try:
        resp = requests.post(
            f"{API_BASE}{token}/answerCallbackQuery",
            json={"callback_query_id": callback_query_id, "text": text[:200], "show_alert": show_alert},
            timeout=5,
        )
        return resp.json()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def get_me() -> Dict[str, Any]:
    token = _token()
    if not token:
        return {"ok": False, "error": "no token"}
    try:
        return requests.get(f"{API_BASE}{token}/getMe", timeout=5).json()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def get_updates(offset: Optional[int] = None, timeout: int = 25) -> Dict[str, Any]:
    token = _token()
    if not token:
        return {"ok": False, "result": []}
    params: Dict[str, Any] = {"timeout": timeout, "allowed_updates": ["message", "callback_query"]}
    if offset is not None:
        params["offset"] = offset
    try:
        return requests.get(f"{API_BASE}{token}/getUpdates", params=params, timeout=timeout + 10).json()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "result": []}
