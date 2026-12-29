from __future__ import annotations

from typing import Any

from app.i18n.ar import MESSAGES_AR
from app.i18n.en import MESSAGES_EN

_CATALOGS: dict[str, dict[str, str]] = {
    "ar": MESSAGES_AR,
    "en": MESSAGES_EN,
}


def t(key: str, lang: str = "ar", **kwargs: Any) -> str:
    """Translate a message key into Arabic (default) or English."""
    catalog = _CATALOGS.get(lang, MESSAGES_AR)
    template = catalog.get(key) or MESSAGES_AR.get(key) or MESSAGES_EN.get(key) or key
    if not kwargs:
        return template
    try:
        return template.format(**kwargs)
    except (KeyError, ValueError):
        return template
