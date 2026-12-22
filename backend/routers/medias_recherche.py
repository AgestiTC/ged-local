"""
Router Recherche de médias — /api/medias (administrateur seulement : clé d'API d'une autre appli)
================================================================================================
Matothèque cliente de lycostorrent (plan docs/plan-integration-lycostorrent-seedmover.md, étape 6).

  GET/PUT/DELETE /medias/reglages          l'adresse de lycostorrent et sa clé d'API (chiffrée, jamais rendue)
  POST           /medias/reglages/tester   lire les trackers (prouve l'adresse ET la clé)
  GET            /medias/trackers          les trackers interrogeables
  GET            /medias/clients           les clients torrent de lycostorrent (pour l'envoi)
  POST           /medias/recherche         lance une recherche → clé (lycostorrent sort sur Internet : confirmé à l'écran)
  GET            /medias/recherche/{cle}   statut + résultats ; le navigateur interroge, rien n'est gardé ici
  POST           /medias/envoi             envoie un résultat au client torrent (étape 7) : le lien est relu CHEZ lycostorrent

Aucun état de recherche chez Matothèque (uvicorn --workers 2) : la clé est celle de lycostorrent.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.medias_recherche import LycoConnecteur
from services import crypto
from services.erreurs_metier import ErreurMetier, Conflit, Introuvable
from services.medias_recherche import appel, client, possession, reglages, resultats
from services.medias_recherche.appel import DestinationIn, IdSimple, confier_au_client, etat_plex

log = get_logger(__name__)
router = APIRouter(prefix="/medias")

_PAS_REGLE = appel.PAS_REGLE
CleRecherche = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.\-]{1,100}$")]


class ReglagesIn(BaseModel):
    url: str = Field(min_length=8, max_length=300)
    # Absente ou vide = inchangée : elle n'est jamais renvoyée à l'écran.
    cle: str | None = Field(default=None, max_length=500)


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def _reglages_dict(c: LycoConnecteur | None) -> dict:
    return {"reglages": None if c is None else {
        "url": c.url, "cle_definie": bool(c.cle_chiffree), "nb_trackers": c.nb_trackers,
        "dernier_essai": _iso(c.dernier_essai), "dernier_etat": c.dernier_etat}}


@router.get("/reglages")
async def lire_reglages(db: AsyncSession = Depends(get_db)) -> dict:
    return _reglages_dict(await reglages.connecteur(db))


@router.put("/reglages")
async def regler(body: ReglagesIn, db: AsyncSession = Depends(get_db)) -> dict:
    nouvelle = (body.cle or "").strip()
    if nouvelle and not client.cle_lisible(nouvelle):
        raise HTTPException(400, "Clé d'API illisible : recopie-la.")
    try:
        url = client.lire_url(body.url)
        await client.verifier_adresse(url)
    except client.ErreurLyco as e:
        raise HTTPException(400, str(e)) from e
    c = await reglages.connecteur(db)
    if not nouvelle:
        if c is None or not c.cle_chiffree:
            raise HTTPException(400, "Saisis la clé d'API que lycostorrent donne à Matothèque (dans lycostorrent : Paramètres › API).")
        if c.url != url:
            raise HTTPException(400, "Adresse changée : ressaisis la clé d'API, l'ancienne n'est pas envoyée ailleurs.")
    if c is None:
        c = LycoConnecteur(url=url)
        db.add(c)
    c.url = url
    if nouvelle:
        c.cle_chiffree = crypto.encrypt(nouvelle)
    c.dernier_etat = c.dernier_essai = c.nb_trackers = None
    await db.commit()
    return _reglages_dict(c)


@router.delete("/reglages")
async def oublier(db: AsyncSession = Depends(get_db)) -> dict:
    """Oublie l'adresse et la clé. Rien n'est touché dans lycostorrent."""
    c = await reglages.connecteur(db)
    if c is not None:
        await db.delete(c)
        await db.commit()
    return {"supprime": c is not None}


@router.post("/reglages/tester")
async def tester(db: AsyncSession = Depends(get_db)) -> dict:
    c = await reglages.connecteur(db)
    if c is None:
        raise HTTPException(409, _PAS_REGLE)
    c.dernier_essai = datetime.now(timezone.utc)
    try:
        async with reglages.ouvrir(c) as lyco:
            c.nb_trackers = len(await lyco.trackers())
        ok, c.dernier_etat = True, "ok"
        message = f"Connexion réussie : lycostorrent répond, {c.nb_trackers} tracker{'s' if c.nb_trackers != 1 else ''} interrogeable{'s' if c.nb_trackers != 1 else ''}."
    except client.ErreurLyco as e:
        ok, c.dernier_etat, message = False, reglages.etat_de(e), str(e)
        log.info("lycostorrent : essai de connexion échoué", etat=c.dernier_etat.split(" :")[0])
    await db.commit()
    return {"ok": ok, "message": message, **_reglages_dict(c)}


@router.get("/trackers")
async def trackers(db: AsyncSession = Depends(get_db)) -> dict:
    liste = await appel.agir(db, "trackers", lambda lyco: lyco.trackers())
    return {"trackers": [{"id": str(t.get("id")), "label": str(t.get("label") or t.get("id"))[:100]}
                         for t in liste if t.get("id") is not None and t.get("enabled", True)]}


@router.get("/clients")
async def clients(db: AsyncSession = Depends(get_db)) -> dict:
    liste = await appel.agir(db, "clients", lambda lyco: lyco.clients())
    return {"clients": [{"id": str(c.get("id")), "label": str(c.get("label") or c.get("id"))[:100],
                         "provider": str(c.get("provider") or "")[:50]} for c in liste if c.get("id") is not None]}


class RechercheIn(BaseModel):
    q: str = Field(min_length=1, max_length=200)
    # D7 : « adult » n'existe pas ici — la validation le refuse (422) avant tout appel.
    cat: Literal["video", "music", "game", "app", "other"] | None = None
    trackers: list[IdSimple] = Field(default_factory=list, max_length=50)

    @field_validator("q")
    @classmethod
    def _q(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Saisis ce que tu cherches.")
        return v


@router.post("/recherche")
async def lancer(body: RechercheIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Lycostorrent interroge ses indexeurs sur Internet : l'écran demande la confirmation Internet avant (D3)."""
    cle = await appel.agir(db, "recherche", lambda lyco: lyco.demarrer(body.q, body.cat, body.trackers))
    log.info("lycostorrent : recherche lancée", categorie=body.cat, trackers=len(body.trackers))
    return {"cle": cle, "aucun_tracker": cle is None}


@router.get("/recherche/{cle}")
async def lire_recherche(cle: Annotated[str, Path(pattern=r"^[A-Za-z0-9_.\-]{1,100}$")],
                         db: AsyncSession = Depends(get_db)) -> dict:
    brut = await appel.agir(db, "resultats", lambda lyco: lyco.resultats(cle))
    statut = {"running": "en_cours", "done": "terminee", "error": "erreur"}.get(str(brut.get("status")), "inconnue")
    base: dict = {"statut": statut, "resultats": [], "adultes_masques": 0, "plex": None}
    if statut != "terminee":
        return base
    items = [i for i in (brut.get("results") or []) if isinstance(i, dict)]
    gardes = [i for i in items if not resultats.est_adulte(i)]
    base["adultes_masques"] = len(items) - len(gardes)
    # Plex (D6) : facultatif, et JAMAIS lu ici — seulement le cache que le worker remplit.
    try:
        possedes = await possession.charger(db)
    except Exception:  # noqa: BLE001 — jamais bloquant : un défaut de cache ne doit pas cacher les résultats
        log.warning("Cache Plex illisible", exc_info=True)
        await db.rollback()
        possedes = None
    base["plex"] = await etat_plex(db, possedes)
    # Tri par sources AVANT de tronquer : les meilleurs résultats ne sont jamais ceux qu'on coupe.
    normalises = [(i, r) for i in gardes if (r := resultats.normaliser(i)) is not None]
    normalises.sort(key=lambda x: (-x[1]["sources"], -x[1]["date_ts"]))
    sortie = []
    for i, r in normalises[:resultats.RESULTATS_MAX]:
        # Plex ne dit rien d'un album ou d'un jeu : seulement les films, les séries et ce dont la catégorie est inconnue.
        if possedes is not None and (resultats.est_video(i) or not resultats.categories(i)):
            r["possede_type"] = possession.trouver(r["titre"], possedes)
            r["deja_possede"] = r["possede_type"] is not None
        sortie.append(r)
    base["resultats"] = sortie
    return base


class EnvoiIn(DestinationIn):
    cle: CleRecherche
    guid: str = Field(min_length=1, max_length=500)


async def _lien_a_envoyer(lyco: client.ClientLyco, cle: str, guid: str) -> str:
    """Relit la recherche chez lycostorrent et en tire le lien du résultat `guid`. Le navigateur n'en voit JAMAIS la forme."""
    brut = await lyco.resultats(cle)
    statut = str(brut.get("status"))
    if statut == "unknown":
        raise ErreurMetier("La recherche a expiré : relance-la.", 410)
    if statut != "done":
        raise Conflit("La recherche n'est pas terminée.")
    trouves = [i for i in (brut.get("results") or []) if isinstance(i, dict) and str(i.get("guid") or "") == guid]
    if not trouves:
        raise Introuvable("Résultat introuvable dans cette recherche : relance-la.")
    if len({str(i.get("download") or "").strip() for i in trouves}) > 1:       # même guid, liens différents : on ne devine pas
        raise Conflit("Plusieurs résultats portent cet identifiant (ambigu) : relance la lecture.")
    item = trouves[0]
    if any(resultats.est_adulte(i) for i in trouves):
        raise ErreurMetier("Envoi refusé : Matothèque n'envoie pas de contenu pour adultes.", 422)
    lien = str(item.get("download") or "").strip()
    if not resultats.lien_valide(lien):
        raise ErreurMetier("Ce résultat n'a pas de lien d'envoi utilisable.", 422)
    return lien


@router.post("/envoi")
async def envoyer(body: EnvoiIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Envoie un résultat au client torrent. Lycostorrent télécharge depuis Internet : l'écran demande la confirmation
    Internet avant (D3). Le lien est relu chez lycostorrent, jamais reçu du navigateur."""
    async def agir(lyco: client.ClientLyco) -> str:
        lien = await _lien_a_envoyer(lyco, body.cle, body.guid)
        return await confier_au_client(lyco, lien, body.client_id, body.categorie)
    nom = await appel.agir(db, "envoi", agir)
    log.info("lycostorrent : résultat envoyé au client torrent", client_id=body.client_id)
    return {"envoye": True, "client": nom[:100]}
