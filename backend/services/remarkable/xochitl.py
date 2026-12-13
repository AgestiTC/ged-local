"""
Le catalogue de la tablette : `<uuid>.metadata` (nom, dossier, date) et `<uuid>.content` (pages).
Fonctions PURES, sans réseau ni disque. Un fichier illisible est ignoré, jamais bloquant : la tablette
peut être en train de l'écrire ; il sera relu à la synchronisation suivante.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone

UUID_TABLETTE = re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
PAGE_TABLETTE = re.compile(r"^[0-9A-Za-z-]{1,64}$")
PROFONDEUR_MAX = 20


@dataclass(frozen=True)
class PageCatalogue:
    id: str
    page_pdf: int | None = None     # page du PDF d'origine derrière les traits (0 = première)


@dataclass(frozen=True)
class NoteCatalogue:
    uuid: str
    nom: str
    dossier: str
    type: str                       # notebook | pdf | epub
    modifie: datetime | None
    pages: tuple[PageCatalogue, ...]

    @property
    def empreinte(self) -> str:
        """Change dès que la note est modifiée ou ses pages réordonnées — pas quand on l'ouvre."""
        quand = self.modifie.isoformat() if self.modifie else ""
        return hashlib.sha256("|".join([quand, *(p.id for p in self.pages)]).encode()).hexdigest()


def _json(brut: bytes | None) -> dict:
    try:
        d = json.loads((brut or b"").decode("utf-8", "replace"))
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def _valeur(d: object) -> object:
    """Le format récent emballe chaque valeur : `{"timestamp": "1:2", "value": 3}`."""
    return d.get("value") if isinstance(d, dict) else d


def _entier(v: object) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def lire_pages(content: dict) -> tuple[PageCatalogue, ...]:
    """Les pages dans l'ordre : format récent (`cPages`) ou ancien (`pages` + `redirectionPageMap`)."""
    pages: list[PageCatalogue] = []
    recent = content.get("cPages")
    if isinstance(recent, dict) and isinstance(recent.get("pages"), list):
        for p in recent["pages"]:
            if isinstance(p, dict) and PAGE_TABLETTE.match(str(p.get("id") or "")) and not _valeur(p.get("deleted")):
                pages.append(PageCatalogue(p["id"], _entier(_valeur(p.get("redir")))))
        return tuple(pages)
    renvois = content.get("redirectionPageMap")
    renvois = renvois if isinstance(renvois, list) else None
    for i, pid in enumerate(content.get("pages") or []):
        if isinstance(pid, str) and PAGE_TABLETTE.match(pid):
            fond = (renvois[i] if i < len(renvois) else None) if renvois is not None else i
            pages.append(PageCatalogue(pid, _entier(fond)))
    return tuple(pages)


def lire_catalogue(fichiers: dict[str, bytes]) -> list[NoteCatalogue]:
    """`{nom de fichier: contenu}` → les notes (ni dossiers, ni corbeille), triées par dossier puis nom."""
    metas = {}
    for nom, brut in fichiers.items():
        uid, _, ext = nom.rpartition(".")
        if ext == "metadata" and UUID_TABLETTE.match(uid):
            m = _json(brut)
            if m:
                metas[uid] = m

    def dossier_de(parent: str) -> str | None:
        """« Travail/2026 » ; None = dans la corbeille."""
        morceaux: list[str] = []
        for _ in range(PROFONDEUR_MAX):
            if parent == "trash":
                return None
            m = metas.get(parent)
            if not m:
                break
            if m.get("deleted"):
                return None
            morceaux.append(str(m.get("visibleName") or "?").replace("/", "-").strip())
            parent = str(m.get("parent") or "")
        return "/".join(reversed(morceaux))

    notes = []
    for uid, m in metas.items():
        if m.get("type") != "DocumentType" or m.get("deleted"):
            continue
        dossier = dossier_de(str(m.get("parent") or ""))
        content = _json(fichiers.get(f"{uid}.content"))
        if dossier is None or not content:
            continue
        try:
            quand = datetime.fromtimestamp(int(m.get("lastModified") or 0) / 1000, tz=timezone.utc)
        except (ValueError, TypeError, OverflowError, OSError):
            quand = None
        genre = str(content.get("fileType") or "notebook")
        notes.append(NoteCatalogue(uid, (str(m.get("visibleName") or "").strip() or "Sans titre")[:200], dossier,
                                   genre if genre in ("pdf", "epub") else "notebook",
                                   quand if quand and quand.year > 2000 else None, lire_pages(content)))
    return sorted(notes, key=lambda n: (n.dossier.casefold(), n.nom.casefold()))
