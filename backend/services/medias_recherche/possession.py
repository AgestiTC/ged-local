"""
« Déjà possédé » (D6) : ce que Plex a déjà, d'après un petit CACHE de Matothèque (étape 6)
==========================================================================================
Lycostorrent garde son index ; Matothèque n'en fait pas un second. Plex n'est JAMAIS lu pendant une requête de
l'écran : un planificateur du worker remplit le cache (au plus toutes les 6 h) et la recherche ne fait que le lire.
On ne garde que « titre normalisé + année » (films) ou « titre normalisé » (séries).
Plex absent ou en panne : `charger` rend l'ancien cache s'il y en a un, sinon None, et la recherche marche quand même.

Le droit de lire Plex se prend par un UPDATE conditionnel de `tente_le`, commité AVANT la lecture : deux processus
(ou deux workers) ne lisent pas Plex en même temps, et après un échec personne n'insiste avant 5 minutes.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal
from logger import get_logger
from models.medias_recherche import PlexTitre, PlexTitresReleve
from services import runtime_config
from services.crypto import decrypt
from services.rangement import noms, plex, series

log = get_logger(__name__)

VALIDITE = timedelta(hours=6)
PAUSE_APRES_ESSAI = timedelta(minutes=5)       # Plex en panne : pas un essai (10 s de délai) toutes les minutes
INTERVALLE_PLANIFICATEUR = timedelta(minutes=30)
_ANNEE_FINALE = re.compile(r"[ ._\-]*[(\[]?(?:19|20)\d{2}[)\]]?$")

cle = series.cle      # « Stranger.Things » = « STRANGER THINGS » = « stranger things »


@dataclass
class Possedes:
    films: dict[str, set[int]] = field(default_factory=dict)      # clé → années (0 = inconnue)
    series: set[str] = field(default_factory=set)


def _sans_annee(titre: str) -> str:
    return _ANNEE_FINALE.sub("", titre.strip()) or titre


def trouver(nom: str, p: Possedes) -> str | None:
    """« serie », « film » ou None : le nom de release correspond-il à ce que Plex a ?
    Un titre sans lettre latine ni chiffre (clé vide après normalisation) ne correspond à rien."""
    nom = (nom or "").strip()
    if not nom:
        return None
    ep = series.lire(nom)
    if ep is not None:
        k = cle(_sans_annee(ep.titre))
        return "serie" if k and k in p.series else None
    t = noms.titre_parlant(nom)
    if t is None:
        return None
    titre, annee = t
    k = cle(titre)
    annees = p.films.get(k) if k else None
    if not annees:
        return None
    if annee is None:
        # Sans année dans le nom, plusieurs films de ce titre (Dune 1984 / 2021) : on ne devine pas.
        return "film" if len(annees) == 1 else None
    return "film" if 0 in annees or any(abs(annee - a) <= 1 for a in annees) else None


def trouver_titre(titre: str, annee: int | None, media_type: str | None, p: Possedes) -> str | None:
    """Comme `trouver`, pour un TITRE déjà propre (grille Découvrir, groupe de Nouveautés) : « film », « serie » ou None.
    `media_type` : « movie » ou « tv » (autre = on ne dit rien)."""
    k = cle(_sans_annee((titre or "").strip()))
    if not k:
        return None
    if media_type == "tv":
        return "serie" if k in p.series else None
    if media_type != "movie":
        return None
    annees = p.films.get(k)
    if not annees:
        return None
    if not annee:
        return "film" if len(annees) == 1 else None
    return "film" if 0 in annees or any(abs(annee - a) <= 1 for a in annees) else None


def possede(nom: str, p: Possedes) -> bool:
    return trouver(nom, p) is not None


def _cache_de(films: list[plex.BibliothequeFilms], bibs: list[plex.Bibliotheque]) -> Possedes:
    p = Possedes()
    for b in films:
        for f in b.films:
            k = cle(f.titre)
            if k:
                p.films.setdefault(k, set()).add(f.annee or 0)
    for b in bibs:
        for e in b.episodes:
            k = cle(_sans_annee(e.serie))
            if k:
                p.series.add(k)
    return p


def _config() -> tuple[str, str]:
    url = (runtime_config.effective("plex_url") or "").strip()
    try:
        jeton = decrypt(runtime_config.effective("plex_token") or "").strip()
    except Exception:  # noqa: BLE001 — jeton illisible : comme absent
        jeton = ""
    return url, jeton


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


async def charger(db: AsyncSession) -> Possedes | None:
    """Les titres de Plex d'après le CACHE seul (même périmé). None : Plex non réglé, ou cache jamais rempli."""
    url, jeton = _config()
    if not url or not jeton:
        return None
    releve = (await db.execute(select(PlexTitresReleve.rafraichi_le).where(PlexTitresReleve.id == "plex"))).first()
    if releve is None or releve[0] is None:
        return None
    p = Possedes()
    for genre, k, annee in (await db.execute(select(PlexTitre.genre, PlexTitre.cle, PlexTitre.annee))).all():
        if not k:
            continue
        if genre == "film":
            p.films.setdefault(k, set()).add(annee)
        else:
            p.series.add(k)
    return p


async def _reserver(db: AsyncSession) -> bool:
    """Prend le droit de lire Plex : ligne créée si besoin (ON CONFLICT DO NOTHING), puis UPDATE conditionnel de
    `tente_le`, COMMITÉ avant toute lecture. Un seul appelant l'obtient."""
    dialecte = db.get_bind().dialect.name
    if dialecte == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    await db.execute(insert(PlexTitresReleve).values(id="plex").on_conflict_do_nothing(index_elements=["id"]))
    maintenant = datetime.now(timezone.utc)
    r = await db.execute(update(PlexTitresReleve).where(
        PlexTitresReleve.id == "plex",
        or_(PlexTitresReleve.tente_le.is_(None), PlexTitresReleve.tente_le < maintenant - PAUSE_APRES_ESSAI),
        or_(PlexTitresReleve.rafraichi_le.is_(None), PlexTitresReleve.rafraichi_le < maintenant - VALIDITE),
    ).values(tente_le=maintenant))
    await db.commit()
    return r.rowcount == 1


async def _remplacer(db: AsyncSession, p: Possedes, maintenant: datetime) -> None:
    await db.execute(delete(PlexTitre))
    db.add_all([PlexTitre(genre="film", cle=k, annee=a) for k, annees in p.films.items() for a in annees]
               + [PlexTitre(genre="serie", cle=k, annee=0) for k in p.series])
    await db.execute(update(PlexTitresReleve).where(PlexTitresReleve.id == "plex")
                     .values(rafraichi_le=maintenant, erreur=None))
    await db.commit()


async def _noter_echec(db: AsyncSession, message: str) -> None:
    await db.rollback()
    await db.execute(update(PlexTitresReleve).where(PlexTitresReleve.id == "plex").values(erreur=message[:300]))
    await db.commit()


async def rafraichir_si_perime(db: AsyncSession) -> str:
    """Remplit le cache si Plex est réglé et le cache périmé. Rend « non_configure », « frais » (rien à faire),
    « pause » (essai récent ou autre processus), « ok » ou « echec »."""
    url, jeton = _config()
    if not url or not jeton:
        return "non_configure"
    if not await _reserver(db):
        ligne = (await db.execute(select(PlexTitresReleve.rafraichi_le).where(PlexTitresReleve.id == "plex"))).first()
        frais = ligne is not None and ligne[0] is not None and datetime.now(timezone.utc) - _aware(ligne[0]) < VALIDITE
        return "frais" if frais else "pause"
    try:
        p = _cache_de(await plex.bibliotheques_films(url, jeton), await plex.bibliotheques_series(url, jeton))
    except plex.PlexIndisponible as e:
        await _noter_echec(db, str(e))
        log.info("Cache Plex : lecture impossible")
        return "echec"
    try:
        await _remplacer(db, p, datetime.now(timezone.utc))
    except Exception as e:  # noqa: BLE001 — écriture refusée (doublon…) : l'ancien cache reste, l'essai est noté
        await _noter_echec(db, f"écriture du cache : {type(e).__name__}")
        log.warning("Cache Plex : écriture impossible", erreur=type(e).__name__)
        return "echec"
    return "ok"


async def etat_plex(db: AsyncSession) -> str:
    """« ok » (cache lu), « non_configure », « indisponible » (dernier essai raté, sans cache) ou « en_attente »."""
    url, jeton = _config()
    if not url or not jeton:
        return "non_configure"
    ligne = (await db.execute(select(PlexTitresReleve.rafraichi_le, PlexTitresReleve.erreur)
                              .where(PlexTitresReleve.id == "plex"))).first()
    if ligne is not None and ligne[0] is not None:
        return "ok"
    return "indisponible" if ligne is not None and ligne[1] else "en_attente"


async def passe() -> None:
    async with AsyncSessionLocal() as db:
        etat = await rafraichir_si_perime(db)
    if etat in ("ok", "echec"):
        log.info("Cache Plex : rafraîchissement", etat=etat)


async def planificateur() -> None:
    """Boucle du worker : le cache est examiné toutes les 30 min (relu seulement s'il a plus de 6 h)."""
    await asyncio.sleep(120)
    while True:
        try:
            await passe()
        except Exception as e:  # noqa: BLE001 — une erreur n'arrête jamais le cycle
            log.error("Cache Plex : passe échouée", erreur=str(e) or type(e).__name__)
        await asyncio.sleep(INTERVALLE_PLANIFICATEUR.total_seconds())
