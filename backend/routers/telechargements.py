"""
Router Téléchargements — /api/telechargements (administrateur seulement : secrets d'une autre appli)
=====================================================================================================
Matothèque cliente de SeedMover (plan docs/plan-integration-lycostorrent-seedmover.md, D1).

  GET/PUT/DELETE /telechargements/reglages        l'adresse de SeedMover, le compte, le secret chiffré
  POST           /telechargements/reglages/tester  se connecter et lire la version de SeedMover
  GET            /telechargements/etat             file, historique, règles et connexions (écran Téléchargements)
  POST           /telechargements/pause            mettre en pause ou reprendre la file
  POST           /telechargements/transferts/{id}/annuler
  PUT            /telechargements/regles/{id}/active
  POST           /telechargements/regles/{id}/essai   essai à blanc (SeedMover liste la seedbox : confirmé à l'écran)
  POST           /telechargements/regles/{id}/lancer  lancer maintenant (idem)
  GET            /telechargements/regles/options   connexions, rangements, destinations du plan de classement (D5)
  POST           /telechargements/regles           créer une règle (arrêtée)
  PUT/DELETE     /telechargements/regles/{id}      la modifier, la supprimer
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.telechargements import SeedmoverConnecteur
from services import crypto
from services.telechargements import actions, client, lecture, reglages, regles

log = get_logger(__name__)
router = APIRouter(prefix="/telechargements")

_PAS_REGLE = "Règle d'abord SeedMover dans Paramètres › Intégrations › Téléchargements."


class ReglagesIn(BaseModel):
    url: str = Field(min_length=8, max_length=300)
    mode: Literal["compte", "jeton"] = "compte"
    compte: str | None = Field(default=None, max_length=200)
    # Absent ou vide = inchangé : il n'est jamais renvoyé à l'écran.
    secret: str | None = Field(default=None, max_length=1000)


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def _reglages_dict(c: SeedmoverConnecteur | None) -> dict:
    return {"reglages": None if c is None else {
        "url": c.url, "mode": c.mode, "compte": c.compte, "secret_defini": bool(c.secret_chiffre),
        "session_ouverte": bool(c.session_chiffree), "version": c.version,
        "dernier_essai": _iso(c.dernier_essai), "dernier_etat": c.dernier_etat}}


def etat_de(e: Exception) -> str:
    if isinstance(e, client.SeedMoverInjoignable):
        return "injoignable"
    if isinstance(e, client.IdentifiantsRefuses):
        return "refuse"
    if isinstance(e, client.TropDeConnexions):
        return "trop_de_connexions"
    return f"erreur : {e}"


@router.get("/reglages")
async def lire_reglages(db: AsyncSession = Depends(get_db)) -> dict:
    return _reglages_dict(await reglages.connecteur(db))


@router.put("/reglages")
async def regler(body: ReglagesIn, db: AsyncSession = Depends(get_db)) -> dict:
    nouveau = (body.secret or "").strip()
    if nouveau and (not nouveau.isascii() or not nouveau.isprintable()):
        raise HTTPException(400, "Secret illisible : recopie-le.")
    compte = (body.compte or "").strip() or None
    if body.mode == "compte" and not compte:
        raise HTTPException(400, "Saisis le nom du compte SeedMover.")
    try:
        url = client.lire_url(body.url)
        await client.verifier_adresse(url)
    except client.ErreurSeedMover as e:
        raise HTTPException(400, str(e)) from e
    c = await reglages.connecteur(db)
    if not nouveau:
        if c is None or not c.secret_chiffre:
            raise HTTPException(400, "Saisis le mot de passe (ou le jeton) de SeedMover.")
        if c.url != url or c.mode != body.mode or (c.compte or None) != compte:
            raise HTTPException(400, "Adresse, mode ou compte changé : ressaisis le secret, l'ancien n'est pas "
                                     "envoyé ailleurs.")
    if c is None:
        c = SeedmoverConnecteur(url=url)
        db.add(c)
    c.url, c.mode, c.compte = url, body.mode, compte if body.mode == "compte" else None
    if nouveau:
        c.secret_chiffre = crypto.encrypt(nouveau)
    reglages.oublier_session(c)                 # nouveaux réglages : la session suivante est rouverte
    c.dernier_etat = c.dernier_essai = c.version = None
    await db.commit()
    return _reglages_dict(c)


@router.delete("/reglages")
async def oublier(db: AsyncSession = Depends(get_db)) -> dict:
    """Oublie l'adresse, le compte, le secret et la session. Rien n'est touché dans SeedMover."""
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
        async with reglages.ouvrir(db, c) as sm:
            c.version = await sm.version()
        ok, c.dernier_etat = True, "ok"
        message = f"Connexion réussie : SeedMover {c.version}."
    except client.ErreurSeedMover as e:
        ok, c.dernier_etat, message = False, etat_de(e), str(e)
        if isinstance(e, client.IdentifiantsRefuses):
            reglages.oublier_session(c)
        log.info("SeedMover : essai de connexion échoué", etat=c.dernier_etat.split(" :")[0])
    await db.commit()
    return {"ok": ok, "message": message, **_reglages_dict(c)}


@router.get("/etat")
async def lire_etat(db: AsyncSession = Depends(get_db)) -> dict:
    """L'état de SeedMover pour l'écran. Une panne de SeedMover n'est pas une erreur de Matothèque : elle est dite
    dans `erreur`, et l'écran garde sa dernière lecture."""
    c = await reglages.connecteur(db)
    if c is None:
        return {"reglee": False}
    base = {"reglee": True, "url": c.url}
    try:
        async with reglages.ouvrir(db, c) as sm:
            donnees = await lecture.etat(sm)
        c.dernier_etat = "ok"
        await db.commit()
        return {**base, "erreur": None, "version": c.version, **donnees}
    except client.ErreurSeedMover as e:
        c.dernier_etat = etat_de(e)
        if isinstance(e, client.IdentifiantsRefuses):
            reglages.oublier_session(c)
        await db.commit()
        return {**base, "erreur": str(e), "etat_connexion": c.dernier_etat.split(" :")[0]}


class PauseIn(BaseModel):
    en_pause: bool


class ActiveIn(BaseModel):
    active: bool


async def _agir(db: AsyncSession, quoi: str, fn: Callable[[client.ClientSeedMover], Awaitable[Any]]) -> Any:
    """Une action sur SeedMover, dans la session gardée. Un refus de SeedMover est rendu tel quel (502)."""
    c = await reglages.connecteur(db)
    if c is None:
        raise HTTPException(409, _PAS_REGLE)
    try:
        async with reglages.ouvrir(db, c) as sm:
            resultat = await fn(sm)
        c.dernier_etat = "ok"
        await db.commit()
    except client.ErreurSeedMover as e:
        c.dernier_etat = etat_de(e)
        if isinstance(e, client.IdentifiantsRefuses):
            reglages.oublier_session(c)
        await db.commit()
        log.info("SeedMover : action refusée", action=quoi, etat=c.dernier_etat.split(" :")[0])
        raise HTTPException(502, str(e)) from e
    log.info("SeedMover : action faite", action=quoi)
    return resultat


@router.post("/pause")
async def pause(body: PauseIn, db: AsyncSession = Depends(get_db)) -> dict:
    return await _agir(db, "pause" if body.en_pause else "reprise", lambda sm: actions.mettre_en_pause(sm, body.en_pause))


@router.post("/transferts/{transfert}/annuler")
async def annuler(transfert: int, db: AsyncSession = Depends(get_db)) -> dict:
    return await _agir(db, "annuler", lambda sm: actions.annuler(sm, transfert))


@router.put("/regles/{regle}/active")
async def activer(regle: int, body: ActiveIn, db: AsyncSession = Depends(get_db)) -> dict:
    return await _agir(db, "regle_active" if body.active else "regle_coupee",
                       lambda sm: actions.activer_regle(sm, regle, body.active))


@router.post("/regles/{regle}/essai")
async def essai(regle: int, db: AsyncSession = Depends(get_db)) -> dict:
    return await _agir(db, "essai_a_blanc", lambda sm: actions.essai_a_blanc(sm, regle))


@router.post("/regles/{regle}/lancer")
async def lancer(regle: int, db: AsyncSession = Depends(get_db)) -> dict:
    return await _agir(db, "lancer", lambda sm: actions.lancer(sm, regle))


class RegleIn(BaseModel):
    nom: str = Field(min_length=1, max_length=200)
    source_conn: str = Field(min_length=1, max_length=100)
    sous_dossier: str | None = Field(default=None, max_length=300)
    filtre: str | None = Field(default=None, max_length=300)
    dest_conn: str = Field(min_length=1, max_length=100)
    noeud_id: int
    strategie: str = Field(default="flat", min_length=1, max_length=50)
    si_existe: Literal["skip", "overwrite", "newer", "rename"] = "skip"


@router.get("/regles/options")
async def options_regles(db: AsyncSession = Depends(get_db)) -> dict:
    return await _agir(db, "options_regles", lambda sm: regles.options(db, sm))


async def _corps(db: AsyncSession, sm: client.ClientSeedMover, body: RegleIn) -> dict:
    try:
        return await regles.corps_seedmover(db, sm, body)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/regles")
async def creer_regle(body: RegleIn, db: AsyncSession = Depends(get_db)) -> dict:
    async def faire(sm):
        corps = {**await _corps(db, sm, body), "enabled": False}     # arrêtée : essai à blanc d'abord
        r = await sm.appeler("POST", "/api/auto-download/rules", json=corps)
        return {"id": int((r or {}).get("id") or 0), "active": False}
    return await _agir(db, "regle_creee", faire)


@router.put("/regles/{regle}")
async def modifier_regle(regle: int, body: RegleIn, db: AsyncSession = Depends(get_db)) -> dict:
    async def faire(sm):
        r = await sm.appeler("PUT", f"/api/auto-download/rules/{regle}", json=await _corps(db, sm, body))
        return {"id": regle, "active": bool((r or {}).get("enabled"))}
    return await _agir(db, "regle_modifiee", faire)


@router.delete("/regles/{regle}")
async def supprimer_regle(regle: int, db: AsyncSession = Depends(get_db)) -> dict:
    """SeedMover oublie aussi la liste de ce que la règle a déjà récupéré ; rien n'est effacé sur le NAS."""
    async def faire(sm):
        await sm.appeler("DELETE", f"/api/auto-download/rules/{regle}")
        return {"id": regle, "supprimee": True}
    return await _agir(db, "regle_supprimee", faire)
