from __future__ import annotations

import html
import re
from urllib.parse import quote

from app.core.constants import VALID_TAG_CHARS
from app.core.exceptions import InvalidTagError

_TAG_CLEAN_RE = re.compile(r"[^A-Z0-9]")


def normalize_tag(raw: str) -> str:
    """Normalize a Clash of Clans player/clan tag into uppercase '#TAG' format.

    Replaces common user typo 'O' (letter O) with '0' (zero) and strips whitespace/#.
    """
    if not raw or not isinstance(raw, str):
        raise InvalidTagError("Empty tag")
    cleaned = raw.strip().upper().replace("O", "0")
    if cleaned.startswith("#"):
        cleaned = cleaned[1:]
    cleaned = _TAG_CLEAN_RE.sub("", cleaned)
    if len(cleaned) < 3 or len(cleaned) > 15:
        raise InvalidTagError(f"Invalid tag length: {raw}")
    if any(ch not in VALID_TAG_CHARS for ch in cleaned):
        raise InvalidTagError(f"Invalid characters in tag: {raw}")
    return f"#{cleaned}"


def encode_tag(tag: str) -> str:
    """URL-encode a normalized tag ('#ABC' -> '%23ABC')."""
    return quote(normalize_tag(tag), safe="")


def esc(value: object) -> str:
    """Safely escape any dynamic value for Telegram HTML parse mode."""
    if value is None:
        return ""
    return html.escape(str(value), quote=False)


def mask_secret(value: str) -> str:
    """Mask tokens or secrets so they are never leaked into logs."""
    if not value:
        return "<empty>"
    if len(value) <= 8:
        return "***"
    return f"{value[:3]}***{value[-3:]}"


def clamp_text(text: str, max_len: int = 3950) -> str:
    """Trim message safely below Telegram's 4096-character HTML message limit."""
    if len(text) <= max_len:
        return text
    return text[: max_len - 20].rstrip() + "\n\n…"
