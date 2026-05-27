from __future__ import annotations

"""Optional Haiku-powered skill picker.

Given a task title + description and a list of installed skills, picks the
best skill (or None). Falls back to None if no API key is configured.
"""

import json
import os
import re
from typing import List, Optional

import _bootstrap  # noqa: F401


def pick_skill(title: str, description: str, candidates: List[dict]) -> Optional[str]:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key or not candidates:
        return None
    try:
        import requests  # noqa: WPS433
    except Exception:
        return None
    bullets = "\n".join(
        f"- {c['name']}: {(c.get('description') or '').strip()[:200]}"
        for c in candidates
    )
    prompt = (
        "Pick the best skill for this task. Reply with JSON only: "
        "{\"skill\": \"<name>\"} or {\"skill\": null} if none fit.\n\n"
        f"Task title: {title}\n"
        f"Task description: {(description or '')[:600]}\n\n"
        f"Skills:\n{bullets}\n"
    )
    try:
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "content-type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": "claude-haiku-4-5-20251001",
                "max_tokens": 80,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=10,
        )
        resp.raise_for_status()
        body = resp.json()
        text = next((c.get("text", "") for c in body.get("content", []) if c.get("type") == "text"), "")
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return None
        data = json.loads(match.group(0))
        name = data.get("skill")
        if not name:
            return None
        valid = {c["name"] for c in candidates}
        return name if name in valid else None
    except Exception:
        return None
