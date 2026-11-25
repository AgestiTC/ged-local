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
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.mail import MailCompte
from services import crypto
from services.mail import connexion, fournisseurs
from services.mail import oauth_microsoft as msoauth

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
        "etiquette_imap": c.etiquette_imap, "resume": c.resume or {}, "auth": c.auth or "mot_de_passe",
        "verifie_le": c.verifie_le.isoformat() if c.verifie_le else None, "erreur": c.erreur,
        "derniere_releve": c.derniere_releve.isoformat() if c.derniere_releve else None,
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
            "passe : utilisez le bouton « Connecter ma boîte Microsoft 365 »."))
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
        secret = crypto.decrypt(c.secret_chiffre or "") or ""
        if c.auth == "oauth_microsoft":
            # Jeton d'accès frais à chaque test ; Microsoft fait tourner le jeton de rafraîchissement.
            jetons = await msoauth.rafraichir(msoauth.reglages(), crypto.decrypt(c.oauth_refresh_chiffre or ""))
            c.oauth_refresh_chiffre = crypto.encrypt(jetons["refresh_token"])
            secret = "oauth:" + jetons["access_token"]
        c.resume = await connexion.tester(
            imap=(c.imap_hote, c.imap_port, c.imap_chiffrement), smtp=smtp, verifier=c.imap_verifier_tls,
            identifiant=c.identifiant, secret=secret, mdp_application=_mdp_application(c.fournisseur))
    except (connexion.ErreurConnexion, msoauth.ErreurOAuth) as e:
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


# ─── OAuth Microsoft (étape 13 bis) : chaque utilisateur connecte SA boîte ────────────────────

@router.get("/mail/oauth/microsoft/demarrer", tags=["Mails"])
async def microsoft_demarrer(qui=Depends(exiger_utilisateur)) -> dict:
    """L'adresse de connexion Microsoft, liée à la session par un `state` signé (10 min)."""
    r = msoauth.reglages()
    if not msoauth.configure(r):
        raise HTTPException(status_code=409, detail=(
            "L'application Microsoft n'est pas encore déclarée : l'administrateur doit renseigner l'ID client, "
            "l'annuaire et le secret (Paramètres › Boîtes mail › Application Microsoft), avec une adresse HTTPS."))
    return {"url": msoauth.url_autorisation(r, msoauth.state_emettre(str(qui.id)))}


def _retour(erreur: str | None = None) -> RedirectResponse:
    from urllib.parse import quote
    cible = "/settings?mail=ok" if erreur is None else f"/settings?mail_erreur={quote(erreur[:300])}"
    return RedirectResponse(cible + "#set-mails", status_code=302)


def utilisateur_ou_rien(request: Request):
    """La personne connectée, ou None : le retour de Microsoft REDIRIGE toujours, il ne lève pas."""
    return getattr(request.state, "utilisateur", None)


@router.get("/mail/oauth/microsoft/callback", tags=["Mails"])
async def microsoft_retour(code: str | None = None, state: str | None = None,
                           error_description: str | None = None, db: AsyncSession = Depends(get_db),
                           qui=Depends(utilisateur_ou_rien)):
    """Retour de Microsoft : vérifie le `state`, échange le code, teste IMAP/SMTP en XOAUTH2, enregistre
    la boîte (ou la met à jour) — jeton de rafraîchissement CHIFFRÉ, aucun mot de passe. Toujours une
    redirection vers Paramètres, avec le résultat en clair."""
    if qui is None:
        return _retour("Session expirée : reconnectez-vous à Matothèque, puis recommencez.")
    if error_description or not code or not state:
        return _retour(f"Connexion Microsoft annulée ou refusée : {(error_description or 'aucun code reçu').splitlines()[0]}")
    r = msoauth.reglages()
    try:
        msoauth.state_verifier(state, str(qui.id))
        jetons = await msoauth.echanger_code(r, code)
        resume = await connexion.tester(imap=msoauth.IMAP, smtp=msoauth.SMTP, verifier=True,
                                        identifiant=jetons["adresse"], secret="oauth:" + jetons["access_token"])
    except (msoauth.ErreurOAuth, connexion.ErreurConnexion) as e:
        log.warning("Connexion Microsoft échouée", motif=str(e))
        return _retour(str(e))
    existante = (await db.execute(select(MailCompte).where(
        MailCompte.utilisateur_id == qui.id, MailCompte.adresse == jetons["adresse"],
        MailCompte.auth == "oauth_microsoft"))).scalar_one_or_none()
    c = existante or MailCompte(utilisateur_id=qui.id, fournisseur="microsoft365", libelle=jetons["adresse"],
                                adresse=jetons["adresse"], imap_hote=msoauth.IMAP[0], imap_port=msoauth.IMAP[1],
                                imap_chiffrement=msoauth.IMAP[2], identifiant=jetons["adresse"],
                                smtp_hote=msoauth.SMTP[0], smtp_port=msoauth.SMTP[1], smtp_chiffrement=msoauth.SMTP[2],
                                auth="oauth_microsoft")
    c.oauth_refresh_chiffre = crypto.encrypt(jetons["refresh_token"])
    c.resume, c.erreur, c.verifie_le = resume, None, datetime.now(timezone.utc)
    if existante is None:
        db.add(c)
    await db.commit()
    log.info("Boîte Microsoft connectée (OAuth)", compte=str(c.id))
    return _retour()


# ─── Relève (étape 14) ─────────────────────────────────────────────────────────────────

@router.post("/mail/comptes/{cid}/relever", tags=["Mails"])
async def relever_maintenant(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Relever maintenant » : met une relève en file (le worker la fait), jamais deux à la fois."""
    from sqlalchemy import text as _text
    from services import job_worker
    c = await _la_mienne(db, cid, qui)
    deja = (await db.execute(_text(
        "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = 'mail_releve' "
        "AND parametres->>'compte_id' = :cid LIMIT 1"), {"cid": str(c.id)})).scalar()
    if deja:
        return {"en_file": True, "deja": True}
    job_id = await job_worker.enqueue(db, "mail_releve", {"compte_id": str(c.id), "cible": c.libelle})
    await db.commit()
    return {"en_file": True, "job_id": job_id}


@router.get("/mail/messages", tags=["Mails"])
async def lister_messages(compte_id: str | None = None, limite: int = 100,
                          db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Les en-têtes relevés des boîtes de l'utilisateur (les plus récents d'abord)."""
    from models.mail import MailMessage
    limite = max(1, min(limite, 500))
    mes = select(MailCompte.id).where(MailCompte.utilisateur_id == qui.id)
    q = select(MailMessage).where(MailMessage.compte_id.in_(mes))
    if compte_id:
        q = q.where(MailMessage.compte_id == (await _la_mienne(db, compte_id, qui)).id)
    rows = (await db.execute(q.order_by(MailMessage.date.desc().nullslast()).limit(limite))).scalars().all()
    return {"messages": [{
        "id": str(m.id), "compte_id": str(m.compte_id), "expediteur": m.expediteur, "expediteur_nom": m.expediteur_nom,
        "objet": m.objet, "date": m.date.isoformat() if m.date else None, "lu": m.lu, "a_pj": m.a_pj,
        "taille": m.taille} for m in rows]}


@router.post("/mail/relever-tout", tags=["Mails"])
async def relever_tout(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Bouton 🔄 de l'en-tête : une relève pour CHAQUE boîte de l'utilisateur (sauf celles déjà en cours)."""
    from sqlalchemy import text as _text
    from services import job_worker
    boites = (await db.execute(select(MailCompte).where(MailCompte.utilisateur_id == qui.id))).scalars().all()
    lancees = 0
    for c in boites:
        deja = (await db.execute(_text(
            "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = 'mail_releve' "
            "AND parametres->>'compte_id' = :cid LIMIT 1"), {"cid": str(c.id)})).scalar()
        if not deja:
            await job_worker.enqueue(db, "mail_releve", {"compte_id": str(c.id), "cible": c.libelle})
            lancees += 1
    await db.commit()
    return {"boites": len(boites), "lancees": lancees}
