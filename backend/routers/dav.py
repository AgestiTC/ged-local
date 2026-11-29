"""
Comptes CalDAV / CardDAV de l'utilisateur connecté — `/api/dav/comptes` (étape D1, 25/11/2026)
=============================================================================================
PERSONNELS : chacun ne voit que ses comptes (mêmes règles que les boîtes mail, décision 10 du
plan mails) ; sans session (authentification éteinte, jeton d'automate) → 409. Le mot de passe
est chiffré et n'est jamais renvoyé ; « Tester » découvre agendas, listes de tâches et carnets.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.dav import DavCompte
from services import crypto
from services.dav import client as dav

router = APIRouter()
log = get_logger(__name__)


def exiger_utilisateur(request: Request):
    """La personne connectée, ou 409 : un agenda est personnel, il faut savoir à qui il est."""
    qui = getattr(request.state, "utilisateur", None)
    if qui is None:
        raise HTTPException(status_code=409, detail=(
            "Connectez-vous : les agendas et contacts sont personnels (authentification requise)."))
    return qui


def _url(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return None
    parties = urlsplit(v)
    if parties.scheme not in ("http", "https") or not parties.netloc:
        raise ValueError("adresse http:// ou https:// attendue")
    if parties.username or parties.password:
        raise ValueError("pas d'identifiant dans l'adresse : utilisez les champs prévus")
    return v


class CompteIn(BaseModel):
    libelle: str = Field(min_length=1, max_length=100)
    url_caldav: str | None = Field(default=None, max_length=500)
    url_carddav: str | None = Field(default=None, max_length=500)
    identifiant: str = Field(min_length=1, max_length=200)
    secret: str | None = Field(default=None, max_length=500)
    tls_verifier: bool = True

    @field_validator("url_caldav", "url_carddav")
    @classmethod
    def _adresse(cls, v: str | None) -> str | None:
        return _url(v)


class ComptePatch(BaseModel):
    libelle: str | None = Field(default=None, min_length=1, max_length=100)
    url_caldav: str | None = Field(default=None, max_length=500)
    url_carddav: str | None = Field(default=None, max_length=500)
    identifiant: str | None = Field(default=None, min_length=1, max_length=200)
    secret: str | None = Field(default=None, max_length=500)   # vide / absent = inchangé
    tls_verifier: bool | None = None

    @field_validator("url_caldav", "url_carddav")
    @classmethod
    def _adresse(cls, v: str | None) -> str | None:
        return _url(v)


def _dict(c: DavCompte) -> dict:
    return {
        "id": str(c.id), "libelle": c.libelle, "url_caldav": c.url_caldav, "url_carddav": c.url_carddav,
        "identifiant": c.identifiant, "secret_defini": bool(c.secret_chiffre), "tls_verifier": c.tls_verifier,
        "collections": c.collections or [], "verifie_le": c.verifie_le.isoformat() if c.verifie_le else None,
        "erreur": c.erreur,
    }


async def _le_mien(db: AsyncSession, cid: str, qui) -> DavCompte:
    try:
        c = await db.get(DavCompte, uuid.UUID(cid))
    except ValueError:
        c = None
    # Le compte d'un autre est « introuvable », pas « interdit » : on ne confirme pas qu'il existe.
    if c is None or str(c.utilisateur_id) != str(qui.id):
        raise HTTPException(status_code=404, detail="Compte introuvable")
    return c


@router.get("/dav/comptes", tags=["Agendas et contacts"])
async def lister(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    rows = (await db.execute(select(DavCompte).where(DavCompte.utilisateur_id == qui.id)
                             .order_by(DavCompte.created_at))).scalars().all()
    return {"comptes": [_dict(c) for c in rows]}


@router.post("/dav/comptes", status_code=201, tags=["Agendas et contacts"])
async def creer(body: CompteIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    if not (body.url_caldav or body.url_carddav):
        raise HTTPException(status_code=422, detail="Indiquez l'adresse CalDAV, CardDAV, ou les deux.")
    c = DavCompte(utilisateur_id=qui.id, libelle=body.libelle.strip(), url_caldav=body.url_caldav,
                  url_carddav=body.url_carddav, identifiant=body.identifiant.strip(),
                  secret_chiffre=crypto.encrypt(body.secret) if body.secret else None,
                  tls_verifier=body.tls_verifier)
    db.add(c)
    await db.commit()
    await db.refresh(c)
    log.info("Compte DAV ajouté", compte=str(c.id))   # jamais l'identifiant ni le secret
    return _dict(c)


@router.patch("/dav/comptes/{cid}", tags=["Agendas et contacts"])
async def modifier(cid: str, body: ComptePatch, db: AsyncSession = Depends(get_db),
                   qui=Depends(exiger_utilisateur)) -> dict:
    c = await _le_mien(db, cid, qui)
    champs = body.model_dump(exclude_unset=True)
    secret = champs.pop("secret", None)
    if secret:
        c.secret_chiffre = crypto.encrypt(secret)
    for k, v in champs.items():
        if v is not None or k in ("url_caldav", "url_carddav"):
            setattr(c, k, v.strip() if isinstance(v, str) else v)
    if not (c.url_caldav or c.url_carddav):
        raise HTTPException(status_code=422, detail="Il faut garder au moins une adresse (CalDAV ou CardDAV).")
    await db.commit()
    await db.refresh(c)
    return _dict(c)


@router.delete("/dav/comptes/{cid}", tags=["Agendas et contacts"])
async def supprimer(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    c = await _le_mien(db, cid, qui)
    await db.delete(c)
    await db.commit()
    return {"ok": True}


@router.post("/dav/comptes/{cid}/tester", tags=["Agendas et contacts"])
async def tester(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Se connecte et découvre agendas / listes de tâches / carnets. Un échec est une RÉPONSE (ok=false,
    motif en français), pas une erreur HTTP : l'écran l'affiche tel quel."""
    c = await _le_mien(db, cid, qui)
    secret = crypto.decrypt(c.secret_chiffre) if c.secret_chiffre else None
    vues: dict[str, dav.Collection] = {}
    erreur = None
    try:
        for champ in ("url_caldav", "url_carddav"):
            url = getattr(c, champ)
            if not url:
                continue
            retenue, cols = await dav.decouvrir_adresse(url, c.identifiant, secret, c.tls_verifier)
            if retenue != url:
                # Adresse corrigée par le client (barre finale ajoutée après un 405) : on garde celle qui
                # marche — c'est aussi celle que l'écran propose de copier dans DAVx⁵.
                setattr(c, champ, retenue)
                log.info("Adresse DAV corrigée (barre finale)", compte=str(c.id), champ=champ)
            for col in cols:
                vues.setdefault(col.url, col)
    except dav.ErreurDav as e:
        erreur = str(e)
    c.verifie_le = datetime.now(timezone.utc)
    c.erreur = erreur
    if erreur is None:
        c.collections = [v.dict() for v in vues.values()]
    await db.commit()
    await db.refresh(c)
    log.info("Compte DAV testé", compte=str(c.id), ok=erreur is None, nb=len(vues))
    return {"ok": erreur is None, "erreur": erreur, "compte": _dict(c)}
