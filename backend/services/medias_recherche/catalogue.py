"""
Nouveautés, Découvrir et Veille de lycostorrent remis sous la forme de Matothèque (étape 7b)
============================================================================================
Mêmes règles que la recherche (`resultats`) :
  - le lien d'un torrent n'atteint JAMAIS le navigateur, sauf un `magnet:` (un lien d'indexeur peut porter sa clé d'API) ;
  - le navigateur désigne un torrent par un IDENTIFIANT calculé ICI : l'empreinte de « indexeur|guid » (un même guid peut
    venir de deux indexeurs), ou à défaut l'empreinte du lien (lycostorrent 0.74 met le LIEN lui-même dans `guid` quand
    l'indexeur n'en donne pas, et un ancien cache n'a pas de `guid` du tout). Le serveur recalcule l'identifiant sur une
    lecture fraîche pour retrouver le torrent et en tirer le vrai lien ; deux torrents de liens différents sous le même
    identifiant = 409 « ambigu », rien n'est envoyé ;
  - aucune affiche : le navigateur ne charge rien d'Internet (décision du 17/12) ;
  - le contenu adulte est écarté (lycostorrent le fait déjà pour la clé d'API ; on le refait : défense en profondeur).
Fonctions pures : aucun accès réseau ni base ici.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from services.erreurs_metier import Conflit
from services.medias_recherche import possession, resultats

GROUPES_MAX = 200
TORRENTS_PAR_GROUPE_MAX = 60
_SOBRE = re.compile(r"^[A-Za-z0-9_.\-]{1,120}$")


def identifiant(brut: dict) -> str | None:
    """Identifiant opaque d'un torrent de lycostorrent, sans lien : jamais d'URL ni de magnet."""
    guid = str(brut.get("guid") or "").strip()
    lien = str(brut.get("download") or "").strip()
    if guid and guid != lien and _SOBRE.fullmatch(guid):
        indexeur = str(brut.get("indexer") or "").strip()
        return "i-" + hashlib.sha256(f"{indexeur}|{guid}".encode("utf-8", "replace")).hexdigest()[:24]
    base = guid or lien
    return "h-" + hashlib.sha256(base.encode("utf-8", "replace")).hexdigest()[:24] if base else None


def est_adulte(brut: dict) -> bool:
    """Le champ `adult` (torrents de lycostorrent 0.74) ou une catégorie Torznab 6xxx. Appliqué à TOUT objet reçu
    (torrent, groupe, carte, fiche, proposition) : lycostorrent ne pose `adult` que sur ses torrents, le reste est
    une défense en profondeur."""
    return bool(brut.get("adult")) or resultats.est_adulte(brut)


def _annee(x: Any) -> int | None:
    try:
        n = int(str(x).strip()[:4])
    except (TypeError, ValueError):
        return None
    return n if 1850 <= n <= 2200 else None


def _id_tmdb(x: Any) -> int | None:
    try:
        n = int(x)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def torrent(brut: Any) -> dict | None:
    """Un torrent de lycostorrent, façon recherche : `guid` = l'identifiant du serveur, `lien` = un magnet ou rien."""
    if not isinstance(brut, dict) or est_adulte(brut):
        return None
    ident = identifiant(brut)
    r = resultats.normaliser(brut)
    if r is None or ident is None:
        return None
    r["guid"] = ident
    badges = brut.get("badges")
    r["badges"] = [str(b)[:40] for b in badges[:12] if b] if isinstance(badges, list) else []
    return r


def _unique(trouves: list[dict]) -> dict | None:
    """Le torrent trouvé ; None si aucun ; 409 si plusieurs ont des liens DIFFÉRENTS (un doublon identique est inoffensif)."""
    if not trouves:
        return None
    if len({str(t.get("download") or "").strip() for t in trouves}) > 1:
        raise Conflit("Plusieurs torrents portent cet identifiant (ambigu) : relance la lecture.")
    return trouves[0]


def retrouver(torrents: Any, ident: str) -> dict | None:
    """Le torrent BRUT d'identifiant `ident` (liste de torrents de lycostorrent), ou None."""
    return _unique([t for t in torrents if isinstance(t, dict) and identifiant(t) == ident] if isinstance(torrents, list) else [])


def retrouver_dans_groupes(groupes: Any, ident: str) -> dict | None:
    trouves: list[dict] = []
    for g in groupes if isinstance(groupes, list) else []:
        if isinstance(g, dict) and isinstance(g.get("torrents"), list):
            trouves += [t for t in g["torrents"] if isinstance(t, dict) and identifiant(t) == ident]
    return _unique(trouves)


def _marquer_possession(r: dict, p: possession.Possedes | None, titre: str, annee: int | None, media_type: str | None) -> None:
    if p is None:
        return
    r["possede_type"] = possession.trouver_titre(titre, annee, media_type, p)
    r["deja_possede"] = r["possede_type"] is not None


def groupe(brut: Any, module_type: str | None, p: possession.Possedes | None) -> dict | None:
    """Un groupe de Nouveautés (une release et ses torrents). None si vide après filtrage."""
    if not isinstance(brut, dict) or est_adulte(brut):
        return None
    torrents = [t for t in (torrent(x) for x in (brut.get("torrents") or [])) if t][:TORRENTS_PAR_GROUPE_MAX]
    if not torrents:
        return None
    titre = str(brut.get("title") or brut.get("clean_title") or torrents[0]["titre"]).strip()[:300]
    annee = _annee(brut.get("year"))
    type_media = brut.get("media_type") if brut.get("media_type") in ("movie", "tv") else module_type
    g = {"titre": titre, "annee": annee, "media_type": type_media, "tmdb_id": _id_tmdb(brut.get("tmdb_id")),
         "artiste": (str(brut.get("artist") or "")[:200]) or None,
         "sources": max((t["sources"] for t in torrents), default=0),
         "deja_possede": None, "possede_type": None, "torrents": torrents}
    if type_media in ("movie", "tv"):       # Plex ne dit rien d'un album : seulement les films et les séries
        _marquer_possession(g, p, titre, annee, type_media)
        if p is not None:
            for t in torrents:
                t["possede_type"] = possession.trouver(t["titre"], p)
                t["deja_possede"] = t["possede_type"] is not None
    return g


def carte(brut: Any, media_type: str, p: possession.Possedes | None) -> dict | None:
    """Une carte de la grille Découvrir."""
    if not isinstance(brut, dict) or est_adulte(brut):
        return None
    titre = str(brut.get("title") or "").strip()
    tmdb = _id_tmdb(brut.get("tmdb_id"))
    if not titre or tmdb is None:
        return None
    annee = _annee(brut.get("year"))
    c = {"tmdb_id": tmdb, "media_type": media_type, "titre": titre[:300], "annee": annee,
         "note": brut.get("vote") if isinstance(brut.get("vote"), (int, float)) else None,
         "nb_torrents": max(0, int(brut["torrent_count"])) if isinstance(brut.get("torrent_count"), int) else 0,
         "deja_possede": None, "possede_type": None}
    _marquer_possession(c, p, titre, annee, media_type)
    return c


def fiche(brut: dict, media_type: str, p: possession.Possedes | None) -> dict | None:
    """Le détail d'un titre : synopsis, genres, note. Pas de bande-annonce : une page externe, hors 100 % local."""
    if est_adulte(brut):
        return None
    titre = str(brut.get("title") or "").strip()
    annee = _annee(brut.get("year"))
    genres = brut.get("genres")
    f = {"tmdb_id": _id_tmdb(brut.get("tmdb_id")), "media_type": media_type, "titre": titre[:300], "annee": annee,
         "resume": str(brut.get("overview") or "")[:3000],
         "genres": [str(x)[:60] for x in genres[:12]] if isinstance(genres, list) else [],
         "note": brut.get("vote") if isinstance(brut.get("vote"), (int, float)) else None,
         "deja_possede": None, "possede_type": None}
    _marquer_possession(f, p, titre, annee, media_type)
    return f


def proposition(brut: Any, p: possession.Possedes | None) -> dict | None:
    """Une proposition d'une veille. Aucun lien de téléchargement (lycostorrent n'en donne pas), `info_url` filtrée."""
    if not isinstance(brut, dict) or est_adulte(brut):
        return None
    try:
        ident = int(brut["id"])
    except (KeyError, TypeError, ValueError):
        return None
    titre = str(brut.get("title") or "").strip()
    if not titre:
        return None
    r = {"id": ident, "titre": titre[:500], "date": (str(brut.get("matched_at") or "")[:30]) or None,
         "info_url": resultats._http(brut.get("info_url")), "indexeur": (str(brut.get("indexer") or "")[:100]) or None,
         "sources": resultats._entier(brut.get("seeders")), "taille": resultats._entier(brut.get("size")),
         "envoyee": brut.get("send_state") == "done", "deja_possede": None, "possede_type": None}
    if p is not None:
        r["possede_type"] = possession.trouver(r["titre"], p)
        r["deja_possede"] = r["possede_type"] is not None
    return r


def veille(brut: Any, p: possession.Possedes | None) -> dict | None:
    """Une veille. Une veille de catégorie adulte n'est pas montrée (lycostorrent la retire déjà pour la clé d'API)."""
    if not isinstance(brut, dict) or est_adulte(brut) or resultats.est_adulte({"category": brut.get("media_type")}):
        return None
    try:
        ident = int(brut["id"])
    except (KeyError, TypeError, ValueError):
        return None
    titre = str(brut.get("title") or "").strip()
    if not titre:
        return None
    propositions = [x for x in (proposition(m, p) for m in (brut.get("matches") or [])[:50]) if x]
    return {"id": ident, "titre": titre[:300], "annee": _annee(brut.get("year")),
            "media_type": (str(brut.get("media_type") or "")[:30]) or None,
            "statut": str(brut.get("status") or "")[:30], "continue": bool(brut.get("continuous")),
            "derniere_verification": (str(brut.get("last_checked_at") or "")[:30]) or None,
            "derniere_trouvaille": (str(brut.get("matched_at") or "")[:30]) or None,
            "propositions": propositions}
