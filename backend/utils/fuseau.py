"""Fuseau horaire du foyer — une seule définition, lue depuis la configuration (`TZ`)."""
from __future__ import annotations

from datetime import datetime, timezone, tzinfo

from config import get_settings


def fuseau_local() -> tzinfo:
    """Fuseau configuré (`tz`, défaut Europe/Paris) ; repli sur celui du système si absent de l'image."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(get_settings().tz or "Europe/Paris")
    except Exception:  # noqa: BLE001 — base de fuseaux absente de l'image
        return datetime.now().astimezone().tzinfo or timezone.utc


def maintenant_local() -> datetime:
    """Heure du foyer : la nuit se lit en heure locale, pas en UTC du conteneur."""
    return datetime.now(fuseau_local())
