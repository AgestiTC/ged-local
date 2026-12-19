"""
Résultats de recherche de lycostorrent remis sous la forme de Matothèque (étape 6).

D7 — contenu adulte : Matothèque ne le demande JAMAIS (la route refuse `adult`), et écarte en plus tout résultat dont
une catégorie Torznab est 6000-6999 (défense en profondeur : lycostorrent filtre déjà de son côté).
Les adresses de téléchargement ne sont PAS relayées au navigateur sauf les `magnet:` : un lien d'indexeur
(Jackett, Prowlarr) peut porter la clé d'API de l'indexeur. L'envoi au client torrent (étape 7) passera par le serveur.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl, urlsplit

RESULTATS_MAX = 500


def categories(item: dict) -> list[Any]:
    """Les catégories d'un résultat : `categories` et `category`, telles que lycostorrent les donne."""
    cats = item.get("categories")
    cats = list(cats) if isinstance(cats, (list, tuple)) else []
    if item.get("category") is not None:
        cats.append(item["category"])
    return cats


_MOTS_ADULTES = ("xxx", "adult")


def _base(c: Any) -> int | None:
    """La centaine de base Torznab d'une catégorie (2040 → 2000), ou None si elle n'est pas numérique."""
    try:
        return (int(c) // 1000) * 1000
    except (TypeError, ValueError):
        return None


def _adulte(c: Any) -> bool:
    if isinstance(c, dict):
        return any(_adulte(c.get(k)) for k in ("id", "name", "label") if c.get(k) is not None)
    if _base(c) is not None:
        return _base(c) == 6000
    return isinstance(c, str) and any(m in c.casefold() for m in _MOTS_ADULTES)


def est_adulte(item: dict) -> bool:
    return any(_adulte(c) for c in categories(item))


def est_video(item: dict) -> bool:
    """Catégorie Torznab films (2xxx) ou séries (5xxx)."""
    for c in categories(item):
        if isinstance(c, dict):
            c = c.get("id")
        if _base(c) in (2000, 5000):
            return True
    return False


def _entier(x: Any) -> int:
    try:
        return max(0, int(x or 0))
    except (TypeError, ValueError):
        return 0


_SECRET = re.compile(r"api[_\-]?key|pass(?:key|word|wd)?|token|secret|torrent_pass|auth|sig(?:nature)?|credential", re.I)


def _http(url: Any) -> str | None:
    """Une page d'information : http(s) seulement, sans identifiants dans l'adresse, et JAMAIS une adresse qui porte un secret.
    On choisit de REFUSER (plutôt que d'effacer la query : `details.php?id=12` perdrait son sens) toute adresse dont un nom de
    paramètre de la query évoque une clé d'API, un mot de passe, un jeton ou une signature."""
    u = str(url or "").strip()
    if not u.lower().startswith(("http://", "https://")) or len(u) > 1000:
        return None
    try:
        d = urlsplit(u)
    except ValueError:
        return None
    if not d.hostname or d.username is not None or d.password is not None:
        return None
    noms = [k for k, _ in parse_qsl(d.query, keep_blank_values=True)] + [k for k, _ in parse_qsl(d.fragment, keep_blank_values=True)]
    if any(_SECRET.search(n) for n in noms) or "apikey" in u.lower():
        return None
    return u


def normaliser(item: Any) -> dict | None:
    if not isinstance(item, dict):
        return None
    titre = str(item.get("title") or "").strip()
    if not titre:
        return None
    lien = str(item.get("download") or "").strip()
    facettes = item.get("facets")
    return {
        "titre": titre[:500],
        "lien": lien[:4000] if lien.lower().startswith("magnet:") else None,
        "info_url": _http(item.get("info_url")),
        "guid": str(item.get("guid") or "")[:500] or None,
        "taille": _entier(item.get("size")),
        "sources": _entier(item.get("seeders")),
        "clients": _entier(item.get("leechers")),
        "date": (str(item.get("pub_display") or item.get("pub_date") or "")[:60]) or None,
        "date_ts": _entier(item.get("pub_ts")),
        "indexeur": (str(item.get("indexer") or "")[:100]) or None,
        "facettes": facettes if isinstance(facettes, dict) else {},
        "deja_possede": None,
        "possede_type": None,       # « film » ou « serie » quand deja_possede est vrai
    }


def lien_valide(lien: str) -> bool:
    """Un lien qu'on peut confier au client torrent : magnet ou http(s), sans caractère de contrôle."""
    return (lien.lower().startswith(("magnet:", "http://", "https://")) and 0 < len(lien) <= 8000
            and not any(ord(c) < 32 or ord(c) == 127 for c in lien))
