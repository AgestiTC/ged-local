"""
Router NetSight — /api/netsight (administrateur seulement : comptes et droits du NAS)
=====================================================================================
  GET/PUT/DELETE /netsight/reglages          le NetSight du réseau local : adresse, site, clé de lecture (chiffrée)
  POST /netsight/reglages/tester             se connecter avec la clé, sans rien garder
  POST /netsight/releve                      lire NetSight maintenant et garder le relevé
  POST /netsight/releve/import               déposer un relevé JSON exporté à la main (NetSight arrêté)
  GET  /netsight/releves?limite=             l'historique des relevés (résumés)
  GET  /netsight/releves/{id}/donnees        un relevé entier, tel que NetSight l'a rendu

Lecture seule côté NetSight ; Matothèque ne lit jamais DSM (plan Partages & droits, D1 et étape 2).
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.netsight import NasReleve, NetsightConnecteur
from services import crypto
from services.netsight import client, reglages, releves

log = get_logger(__name__)
router = APIRouter(prefix="/netsight")

_PAS_REGLE = "Règle d'abord NetSight dans Paramètres › Intégrations › NetSight (MATO)."


class ReglagesIn(BaseModel):
    url: str = Field(min_length=8, max_length=300)
    site_id: int = Field(ge=1, le=1_000_000_000)
    # Absente ou vide = inchangée : elle n'est jamais renvoyée à l'écran.
    cle: str | None = Field(default=None, max_length=500)


def _iso(d) -> str | None:
    return d.isoformat() if d else None


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


async def _etat(db: AsyncSession, c: NetsightConnecteur | None) -> dict:
    d = await releves.dernier(db)
    return {"reglages": None if c is None else {
        "url": c.url, "site_id": c.site_id, "cle_definie": bool(c.cle_chiffree),
        "dernier_essai": _iso(c.dernier_essai), "dernier_etat": c.dernier_etat},
        "dernier_releve": releves.resume(d) if d else None}


async def _connecteur(db: AsyncSession) -> NetsightConnecteur:
    c = await reglages.connecteur(db)
    if c is None:
        raise HTTPException(409, _PAS_REGLE)
    return c


def _http(e: Exception) -> HTTPException:
    if isinstance(e, client.NetsightInjoignable):
        return HTTPException(503, str(e))
    if isinstance(e, releves.ReleveInvalide):
        return HTTPException(502, f"NetSight a rendu un relevé illisible : {e}")
    return HTTPException(502, str(e))


# ─── Réglages ────────────────────────────────────────────────────────────────────────────────────────

@router.get("/reglages")
async def lire_reglages(db: AsyncSession = Depends(get_db)) -> dict:
    return await _etat(db, await reglages.connecteur(db))


@router.put("/reglages")
async def regler(body: ReglagesIn, db: AsyncSession = Depends(get_db)) -> dict:
    nouvelle = (body.cle or "").strip()
    if not nouvelle.isascii() or not nouvelle.isprintable():
        raise HTTPException(400, "Clé illisible : recopie-la depuis NetSight › Paramètres › Intégrations › Lecture par Matothèque.")
    try:
        url = client.lire_url(body.url)
        await client.verifier_adresse(url)
    except client.ErreurNetsight as e:
        raise HTTPException(400, str(e)) from e
    c = await reglages.connecteur(db)
    if not nouvelle:
        if c is None or not c.cle_chiffree:
            raise HTTPException(400, "Saisis la clé de lecture générée dans NetSight pour ce site.")
        if c.url != url:
            raise HTTPException(400, "Nouvelle adresse : ressaisis la clé, l'ancienne n'est pas envoyée à un autre serveur.")
    if c is None:
        c = NetsightConnecteur(url=url, site_id=body.site_id)
        db.add(c)
    c.url, c.site_id = url, body.site_id
    if nouvelle:
        c.cle_chiffree = crypto.encrypt(nouvelle)
    c.dernier_etat = c.dernier_essai = None
    await db.commit()
    return await _etat(db, c)


@router.delete("/reglages")
async def oublier(db: AsyncSession = Depends(get_db)) -> dict:
    """Oublie l'adresse et la clé. Les relevés déjà reçus restent."""
    c = await reglages.connecteur(db)
    if c is not None:
        await db.delete(c)
        await db.commit()
    return {"supprime": c is not None}


@router.post("/reglages/tester")
async def tester(db: AsyncSession = Depends(get_db)) -> dict:
    """Lit NetSight sans rien garder : dit si la clé passe et ce que le relevé contient."""
    c = await _connecteur(db)
    c.dernier_essai = _maintenant()
    try:
        async with reglages.ouvrir(c) as n:
            d = releves.valider(await n.export_droits(c.site_id))
        ok, c.dernier_etat = True, "ok"
        nom = d["site"].get("nom") or f"site {c.site_id}"
        message = (f"Connexion réussie : {nom}, {len(d['comptes'] or [])} comptes, {len(d['groupes'] or [])} groupes, "
                   f"{len(d['shares'])} partages." if d["actif"]
                   else f"Connexion réussie : {nom}, mais {d.get('raison') or 'le module « comptes et droits » est inactif'}.")
    except (client.ErreurNetsight, crypto.ErreurCrypto, releves.ReleveInvalide) as e:
        ok, message, c.dernier_etat = False, str(e), reglages.etat_de(e)
    await db.commit()
    return {"ok": ok, "message": message, **await _etat(db, c)}


# ─── Relevés ─────────────────────────────────────────────────────────────────────────────────────────

@router.post("/releve")
async def relever(db: AsyncSession = Depends(get_db)) -> dict:
    """Lit NetSight maintenant. Un relevé identique au dernier n'est pas réécrit (`nouveau: false`)."""
    c = await _connecteur(db)
    c.dernier_essai = _maintenant()
    try:
        r, nouveau = await releves.relever(db, c)
    except (client.ErreurNetsight, crypto.ErreurCrypto, releves.ReleveInvalide) as e:
        c.dernier_etat = reglages.etat_de(e)
        await db.commit()
        log.warning("netsight_releve_echec", etat=c.dernier_etat)
        raise _http(e) from e
    c.dernier_etat = "ok"
    await db.commit()
    log.info("netsight_releve", nouveau=nouveau, partages=r.nb_partages, actif=r.actif)
    return {"nouveau": nouveau, "releve": releves.resume(r)}


@router.post("/releve/import")
async def importer(fichier: UploadFile, db: AsyncSession = Depends(get_db)) -> dict:
    """Le repli quand NetSight est arrêté : le JSON téléchargé depuis NetSight, déposé ici."""
    corps = await fichier.read(releves.TAILLE_MAX + 1)
    if len(corps) > releves.TAILLE_MAX:
        raise HTTPException(413, "Fichier trop gros (plus de 16 Mio) : ce n'est pas un relevé NetSight.")
    try:
        donnees = json.loads(corps)
    except ValueError as e:
        raise HTTPException(400, "Ce fichier n'est pas du JSON.") from e
    try:
        r, nouveau = await releves.enregistrer(db, donnees, "import")
    except releves.ReleveInvalide as e:
        raise HTTPException(400, str(e)) from e
    await db.commit()
    log.info("netsight_releve_import", nouveau=nouveau, partages=r.nb_partages)
    return {"nouveau": nouveau, "releve": releves.resume(r)}


@router.get("/releves")
async def lister(limite: int = 20, db: AsyncSession = Depends(get_db)) -> dict:
    return {"releves": [releves.resume(r) for r in await releves.lister(db, limite)]}


@router.get("/releves/{releve_id}/donnees")
async def donnees(releve_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    try:
        rid = uuid.UUID(releve_id)
    except ValueError:
        raise HTTPException(404, "Relevé introuvable") from None
    r = await db.get(NasReleve, rid)
    if r is None:
        raise HTTPException(404, "Relevé introuvable")
    return {**releves.resume(r), "donnees": r.donnees}
