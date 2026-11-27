"""
Répondre à un mail — plan mails, étapes 16 et 18 (`services/mail/reponse.py`)
============================================================================
- `GET  /mail/messages/{mid}/reponse`            : ce que la fenêtre pré-remplit (à qui, objet, signature, SMTP ?)
- `POST /mail/messages/{mid}/reponse/rediger`    : texte proposé par l'IA LOCALE, d'après la consigne
- `POST /mail/messages/{mid}/reponse/brouillon`  : dépôt dans Brouillons (une écriture dans la boîte)
- `POST /mail/messages/{mid}/reponse/envoyer`    : envoi SMTP, journalisé ; le mail passe « traité »

Le mail d'origine est relu sur la boîte en LECTURE SEULE (il n'est pas marqué lu). Une boîte est
personnelle : on ne répond que depuis les siennes.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from routers.mail import _message_a_moi, _message_dict, _noms, exiger_utilisateur
from services.mail import reponse

router = APIRouter()
log = get_logger(__name__)


async def _original(db: AsyncSession, compte, mail) -> dict:
    """Les en-têtes et le texte du mail d'origine, relus en LECTURE SEULE. 502 avec le motif sinon."""
    from services.mail import connexion, lecture
    from services.mail import oauth_microsoft as msoauth
    from services.mail.releve import secret_de
    if mail.taille and mail.taille > lecture.TAILLE_MAX:
        raise HTTPException(502, "Mail trop volumineux pour être relu.")
    try:
        dossier = lecture.dossier_imap(compte, mail)
        secret = await secret_de(db, compte)
        bruts = await asyncio.to_thread(
            lecture._lire_plusieurs_sync, (compte.imap_hote, compte.imap_port, compte.imap_chiffrement),
            compte.imap_verifier_tls, compte.identifiant, secret, dossier, mail.uidvalidity, [mail.uid])
    except (lecture.ErreurLecture, msoauth.ErreurOAuth) as e:
        raise HTTPException(502, str(e)) from e
    except Exception as e:  # noqa: BLE001 — tout échec IMAP devient un motif lisible
        raise HTTPException(502, connexion.traduire(e, "IMAP")) from e
    brut = bruts.get(mail.uid)
    if brut is None:
        raise HTTPException(502, "Ce mail n'est plus sur le serveur (supprimé ou déplacé).")
    return reponse.lire_entetes(brut)


async def _personne(db: AsyncSession, qui) -> str:
    from models.auth import Utilisateur
    u = await db.get(Utilisateur, qui.id)
    return ((u.nom or u.identifiant) if u else None) or getattr(qui, "nom", None) or ""


def _signature(compte, personne: str) -> str:
    """Décision R-1 : la signature de la BOÎTE, sinon le nom de la personne."""
    return (compte.signature or "").strip() or personne


@router.get("/mail/messages/{mid}/reponse", tags=["Mails"])
async def preparer(mid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    m, c = await _message_a_moi(db, mid, qui)
    entetes = await _original(db, c, m)
    personne = await _personne(db, qui)
    return {"a": reponse.destinataire(entetes) or (m.expediteur or ""),
            "objet": reponse.objet_reponse(entetes["objet"] or m.objet),
            "personne": personne, "signature": _signature(c, personne),
            "signature_de_la_boite": bool((c.signature or "").strip()), "envoi_possible": bool(c.smtp_hote),
            "boite": {"libelle": c.libelle, "adresse": c.adresse}}


class RedigerIn(BaseModel):
    consigne: str | None = Field(default=None, max_length=1000)


@router.post("/mail/messages/{mid}/reponse/rediger", tags=["Mails"])
async def rediger(mid: str, body: RedigerIn | None = None, db: AsyncSession = Depends(get_db),
                  qui=Depends(exiger_utilisateur)) -> dict:
    """« ✨ Rédiger » : l'IA LOCALE propose le texte. Rien n'est écrit dans la boîte, rien n'est envoyé."""
    m, c = await _message_a_moi(db, mid, qui)
    entetes = await _original(db, c, m)
    personne = await _personne(db, qui)
    try:
        r = await reponse.rediger(entetes, personne=personne, consigne=(body.consigne if body else None))
    except reponse.ErreurReponse as e:
        raise HTTPException(409, str(e)) from e
    return {**r, "au_nom_de": personne, "le": datetime.now(timezone.utc).isoformat()}


class ReponseIn(BaseModel):
    a: str = Field(min_length=3, max_length=2000)
    texte: str = Field(min_length=1, max_length=reponse.REPONSE_MAX)


async def _message(db: AsyncSession, qui, mid: str, body: ReponseIn):
    m, c = await _message_a_moi(db, mid, qui)
    try:
        destinataires = reponse.adresses_valides(body.a)
    except reponse.ErreurReponse as e:
        raise HTTPException(422, str(e)) from e
    entetes = await _original(db, c, m)
    personne = await _personne(db, qui)
    try:
        msg = reponse.construire(de_nom=personne or None, de_adresse=c.adresse, a=destinataires,
                                 objet=reponse.objet_reponse(entetes["objet"] or m.objet), texte=body.texte,
                                 signature=_signature(c, personne), entetes=entetes)
    except (reponse.ErreurReponse, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    return m, c, msg, destinataires


@router.post("/mail/messages/{mid}/reponse/brouillon", tags=["Mails"])
async def brouillon(mid: str, body: ReponseIn, db: AsyncSession = Depends(get_db),
                    qui=Depends(exiger_utilisateur)) -> dict:
    """« Créer le brouillon » : déposé dans Brouillons, à relire et envoyer depuis le client mail."""
    from services import audit
    _m, c, msg, destinataires = await _message(db, qui, mid, body)
    try:
        dossier = await reponse.deposer_brouillon(db, c, msg)
    except reponse.ErreurReponse as e:
        raise HTTPException(502, str(e)) from e
    await audit.emit("mail_brouillon", "info", cible=c.adresse, message="Brouillon de réponse déposé dans la boîte",
                     detail={"a": destinataires, "objet": str(msg["Subject"]), "dossier": dossier})
    return {"dossier": dossier}


@router.post("/mail/messages/{mid}/reponse/envoyer", tags=["Mails"])
async def envoyer(mid: str, body: ReponseIn, db: AsyncSession = Depends(get_db),
                  qui=Depends(exiger_utilisateur)) -> dict:
    """« Envoyer maintenant » (décision R-2 : sans confirmation de plus). Journal AVANT l'envoi — qui, à qui,
    objet, jamais le corps — : sans trace, pas d'envoi. Le mail d'origine passe « traité »."""
    from services import audit
    m, c, msg, destinataires = await _message(db, qui, mid, body)
    if not c.smtp_hote:
        raise HTTPException(409, "Cette boîte n'a pas de serveur d'envoi (SMTP) : créez un brouillon, ou réglez "
                                 "l'envoi dans Paramètres › Mes boîtes.")
    detail = {"de": c.adresse, "a": destinataires, "objet": str(msg["Subject"]), "message_id": str(msg["Message-ID"])}
    await audit.emit_strict("mail_envoi", "info", cible=c.adresse, message="Réponse envoyée depuis Matothèque",
                            detail=detail)
    try:
        copie = await reponse.envoyer(db, c, msg)
    except reponse.ErreurReponse as e:
        await audit.emit("mail_envoi", "error", cible=c.adresse, message=str(e)[:300], detail=detail)
        raise HTTPException(502, str(e)) from e
    m.statut, m.statut_par, m.statut_le = "traite", qui.id, datetime.now(timezone.utc)
    await db.commit()
    log.info("Réponse envoyée", compte=str(c.id), mail=str(m.id), destinataires=len(destinataires))
    return {"envoye": True, "copie": copie, "mail": _message_dict(m, await _noms(db, {m.statut_par}))}
