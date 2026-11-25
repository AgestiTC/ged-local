"""
Boîtes mail de l'utilisateur connecté — `/api/mail/*` (plan mails, étape 13, 25/11/2026)
=======================================================================================
PERSONNELLES (décision 10 du plan) : 409 sans session, 404 sur la boîte d'un autre, interdites aux
jetons d'automate (`acces.INTERDIT_AUX_JETONS`). « Tester et connecter » : la boîte n'est
enregistrée que si IMAP (et SMTP s'il est rempli) répond. Mot de passe chiffré, jamais rendu.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.mail import MailCompte
from services import crypto
from services.mail import connexion, fournisseurs

router = APIRouter()
log = get_logger(__name__)

Chiffrement = Literal["ssl", "starttls"]
HOTE = r"^[A-Za-z0-9.-]+$"


def exiger_utilisateur(request: Request):
    """La personne connectée, ou 409 : une boîte mail est personnelle."""
    qui = getattr(request.state, "utilisateur", None)
    if qui is None:
        raise HTTPException(status_code=409, detail=(
            "Connectez-vous : les boîtes mail sont personnelles (authentification requise)."))
    return qui


class CompteIn(BaseModel):
    fournisseur: str = Field(default="imap", max_length=40)
    libelle: str = Field(min_length=1, max_length=100)
    adresse: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$")
    imap_hote: str = Field(min_length=1, max_length=255, pattern=HOTE)
    imap_port: int = Field(default=993, ge=1, le=65535)
    imap_chiffrement: Chiffrement = "ssl"
    imap_verifier_tls: bool = True
    identifiant: str = Field(min_length=1, max_length=320)
    secret: str = Field(min_length=1, max_length=500)
    smtp_hote: str | None = Field(default=None, max_length=255, pattern=HOTE)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_chiffrement: Chiffrement | None = None
    fenetre_jours: int = Field(default=7, ge=1, le=365)
    etiquette_imap: bool = False


class ComptePatch(BaseModel):
    libelle: str | None = Field(default=None, min_length=1, max_length=100)
    secret: str | None = Field(default=None, max_length=500)    # vide / absent = inchangé
    fenetre_jours: int | None = Field(default=None, ge=1, le=365)
    etiquette_imap: bool | None = None


def _dict(c: MailCompte) -> dict:
    return {
        "id": str(c.id), "fournisseur": c.fournisseur, "libelle": c.libelle, "adresse": c.adresse,
        "imap_hote": c.imap_hote, "imap_port": c.imap_port, "imap_chiffrement": c.imap_chiffrement,
        "imap_verifier_tls": c.imap_verifier_tls, "identifiant": c.identifiant,
        "secret_defini": bool(c.secret_chiffre), "smtp_hote": c.smtp_hote, "smtp_port": c.smtp_port,
        "smtp_chiffrement": c.smtp_chiffrement, "fenetre_jours": c.fenetre_jours,
        "etiquette_imap": c.etiquette_imap, "resume": c.resume or {},
        "verifie_le": c.verifie_le.isoformat() if c.verifie_le else None, "erreur": c.erreur,
    }


async def _la_mienne(db: AsyncSession, cid: str, qui) -> MailCompte:
    try:
        c = await db.get(MailCompte, uuid.UUID(cid))
    except ValueError:
        c = None
    if c is None or str(c.utilisateur_id) != str(qui.id):
        raise HTTPException(status_code=404, detail="Boîte introuvable")
    return c


def _mdp_application(cle: str) -> bool:
    return bool(fournisseurs.FOURNISSEURS.get(cle, {}).get("mot_de_passe_application"))


@router.get("/mail/fournisseurs", tags=["Mails"])
async def lister_fournisseurs() -> dict:
    return {"fournisseurs": fournisseurs.liste()}


@router.get("/mail/comptes", tags=["Mails"])
async def lister(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    rows = (await db.execute(select(MailCompte).where(MailCompte.utilisateur_id == qui.id)
                             .order_by(MailCompte.created_at))).scalars().all()
    return {"comptes": [_dict(c) for c in rows]}


@router.post("/mail/comptes", status_code=201, tags=["Mails"])
async def tester_et_connecter(body: CompteIn, db: AsyncSession = Depends(get_db),
                              qui=Depends(exiger_utilisateur)) -> dict:
    """Teste IMAP (+ SMTP s'il est rempli) PUIS enregistre ; un échec n'enregistre rien (422 + motif)."""
    if fournisseurs.exige_oauth(body.fournisseur):
        raise HTTPException(status_code=409, detail=(
            "Microsoft (Exchange / Microsoft 365 / Outlook.com) impose une connexion OAuth, pas un mot de "
            "passe : elle demande d'enregistrer une application Azure et n'est pas encore branchée."))
    smtp = (body.smtp_hote, body.smtp_port or 587, body.smtp_chiffrement or "starttls") if body.smtp_hote else None
    try:
        resume = await connexion.tester(
            imap=(body.imap_hote, body.imap_port, body.imap_chiffrement), smtp=smtp,
            verifier=body.imap_verifier_tls, identifiant=body.identifiant, secret=body.secret,
            mdp_application=_mdp_application(body.fournisseur))
    except connexion.ErreurConnexion as e:
        raise HTTPException(status_code=422, detail=str(e))
    c = MailCompte(utilisateur_id=qui.id, fournisseur=body.fournisseur, libelle=body.libelle.strip(),
                   adresse=body.adresse.strip(), imap_hote=body.imap_hote, imap_port=body.imap_port,
                   imap_chiffrement=body.imap_chiffrement, imap_verifier_tls=body.imap_verifier_tls,
                   identifiant=body.identifiant.strip(), secret_chiffre=crypto.encrypt(body.secret),
                   smtp_hote=body.smtp_hote, smtp_port=smtp[1] if smtp else None,
                   smtp_chiffrement=smtp[2] if smtp else None, fenetre_jours=body.fenetre_jours,
                   etiquette_imap=body.etiquette_imap, resume=resume,
                   verifie_le=datetime.now(timezone.utc))
    db.add(c)
    await db.commit()
    await db.refresh(c)
    log.info("Boîte mail connectée", compte=str(c.id), fournisseur=c.fournisseur)   # jamais l'adresse ni le secret
    return _dict(c)


@router.post("/mail/comptes/{cid}/tester", tags=["Mails"])
async def tester(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Re-teste une boîte enregistrée. Un échec est une RÉPONSE (ok=false + motif), pas une erreur HTTP."""
    c = await _la_mienne(db, cid, qui)
    smtp = (c.smtp_hote, c.smtp_port, c.smtp_chiffrement) if c.smtp_hote else None
    erreur = None
    try:
        c.resume = await connexion.tester(
            imap=(c.imap_hote, c.imap_port, c.imap_chiffrement), smtp=smtp, verifier=c.imap_verifier_tls,
            identifiant=c.identifiant, secret=crypto.decrypt(c.secret_chiffre or "") or "",
            mdp_application=_mdp_application(c.fournisseur))
    except connexion.ErreurConnexion as e:
        erreur = str(e)
    c.erreur = erreur
    c.verifie_le = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(c)
    return {"ok": erreur is None, "erreur": erreur, "compte": _dict(c)}


@router.patch("/mail/comptes/{cid}", tags=["Mails"])
async def modifier(cid: str, body: ComptePatch, db: AsyncSession = Depends(get_db),
                   qui=Depends(exiger_utilisateur)) -> dict:
    c = await _la_mienne(db, cid, qui)
    champs = body.model_dump(exclude_unset=True)
    secret = champs.pop("secret", None)
    if secret:
        c.secret_chiffre = crypto.encrypt(secret)
    for k, v in champs.items():
        if v is not None:
            setattr(c, k, v)
    await db.commit()
    await db.refresh(c)
    return _dict(c)


@router.delete("/mail/comptes/{cid}", tags=["Mails"])
async def supprimer(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    c = await _la_mienne(db, cid, qui)
    await db.delete(c)
    await db.commit()
    return {"ok": True}
