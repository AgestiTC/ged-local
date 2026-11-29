"""
Rédiger un mail — plan mails, étapes 16 et 18 (`services/mail/reponse.py`)
=========================================================================
Répondre (27/11/2026), puis répondre à tous, transférer, écrire un nouveau mail, joindre des fichiers
(29/11/2026) — une seule fenêtre, les mêmes garde-fous :

- `GET  /mail/messages/{mid}/reponse?mode=`          : ce que la fenêtre pré-remplit (À, Cc, objet, signature,
                                                       SMTP ?, pièces jointes d'origine pour un transfert)
- `POST /mail/messages/{mid}/reponse/rediger`        : texte proposé par l'IA LOCALE, d'après la consigne
- `POST /mail/messages/{mid}/reponse/brouillon`      : dépôt dans Brouillons (une écriture dans la boîte)
- `POST /mail/messages/{mid}/reponse/envoyer`        : envoi SMTP, journalisé ; une réponse passe « traité »
- `GET  /mail/comptes/{cid}/nouveau`                 : signature et SMTP de la boîte, pour un nouveau mail
- `POST /mail/comptes/{cid}/nouveau/brouillon|envoyer`

Brouillon et envoi reçoivent un formulaire `multipart` : `a`, `cc`, `objet`, `texte`, `mode`, `garder_pj`
(transfert : joindre les pièces d'origine) et `fichiers` (pièces ajoutées). Le mail d'origine est relu
sur la boîte en LECTURE SEULE. Une boîte est personnelle : on n'écrit que depuis les siennes.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from routers.mail import _la_mienne, _message_a_moi, _message_dict, _noms, exiger_utilisateur
from services.mail import reponse

router = APIRouter()
log = get_logger(__name__)

#: Pièces ajoutées depuis le poste : au plus ce total. Plus bas que la limite du mail entier, parce que
#: le proxy TLS (AppSec) refuse les corps de requête au-delà de ~10 Mo (constaté le 16/11/2026).
UPLOAD_MAX = 10 * 1024 * 1024
_MODE_REPONSE = "^(repondre|tous|transferer)$"


async def _brut(db: AsyncSession, compte, mail) -> bytes:
    """Le mail d'origine, relu en LECTURE SEULE. 502 avec le motif sinon."""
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
    return brut


async def _original(db: AsyncSession, compte, mail) -> dict:
    return reponse.lire_entetes(await _brut(db, compte, mail))


async def _personne(db: AsyncSession, qui) -> str:
    from models.auth import Utilisateur
    u = await db.get(Utilisateur, qui.id)
    return ((u.nom or u.identifiant) if u else None) or getattr(qui, "nom", None) or ""


def _signature(compte, personne: str) -> str:
    """Décision R-1 : la signature de la BOÎTE, sinon le nom de la personne."""
    return (compte.signature or "").strip() or personne


def _boite(c, personne: str) -> dict:
    return {"personne": personne, "signature": _signature(c, personne),
            "signature_de_la_boite": bool((c.signature or "").strip()), "envoi_possible": bool(c.smtp_hote),
            "boite": {"libelle": c.libelle, "adresse": c.adresse}}


@router.get("/mail/messages/{mid}/reponse", tags=["Mails"])
async def preparer(mid: str, mode: str = Query("repondre", pattern=_MODE_REPONSE), db: AsyncSession = Depends(get_db),
                   qui=Depends(exiger_utilisateur)) -> dict:
    m, c = await _message_a_moi(db, mid, qui)
    brut = await _brut(db, c, m)
    entetes = reponse.lire_entetes(brut)
    personne = await _personne(db, qui)
    pieces: list[dict] = []
    if mode == "transferer":
        a, cc, objet = "", "", reponse.objet_transfert(entetes["objet"] or m.objet)
        pieces = [{"nom": p["nom"], "taille": len(p["contenu"])} for p in reponse.pieces_jointes(brut)]
    elif mode == "tous":
        a, cc = reponse.destinataires_tous(entetes, c.adresse)
        objet = reponse.objet_reponse(entetes["objet"] or m.objet)
    else:
        a, cc = reponse.destinataire(entetes) or (m.expediteur or ""), ""
        objet = reponse.objet_reponse(entetes["objet"] or m.objet)
    return {"mode": mode, "a": a, "cc": cc, "objet": objet, "pieces_origine": pieces, **_boite(c, personne)}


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


async def _fichiers(fichiers: list[UploadFile] | None) -> list[dict]:
    """Les pièces ajoutées depuis le poste, lues en mémoire dans la limite d'`UPLOAD_MAX`."""
    pieces, total = [], 0
    for f in fichiers or []:
        if not f.filename:
            continue
        contenu = await f.read(UPLOAD_MAX + 1 - total)
        total += len(contenu)
        if total > UPLOAD_MAX:
            raise HTTPException(413, f"Pièces ajoutées trop lourdes : au plus {UPLOAD_MAX // 1024 // 1024} Mo "
                                     "depuis le poste.")
        pieces.append({"nom": f.filename, "type": f.content_type or "application/octet-stream", "contenu": contenu})
    return pieces


async def _composer(db: AsyncSession, qui, c, *, mode: str, a: str, cc: str, objet: str, texte: str,
                    pieces: list[dict], entetes: dict):
    try:
        destinataires = reponse.adresses_valides(a)
        copies = reponse.adresses_valides(cc, obligatoire=False)
        if len(destinataires) + len(copies) > reponse.DESTINATAIRES_MAX:
            raise reponse.ErreurReponse(f"Au plus {reponse.DESTINATAIRES_MAX} destinataires (À et Cc).")
        personne = await _personne(db, qui)
        msg = reponse.construire(de_nom=personne or None, de_adresse=c.adresse, a=destinataires, cc=copies,
                                 objet=reponse.objet_libre(objet), texte=texte, signature=_signature(c, personne),
                                 entetes=entetes, mode=mode, pieces=pieces)
    except (reponse.ErreurReponse, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    return msg, destinataires + copies


async def _du_message(db, qui, mid: str, mode: str, a: str, cc: str, objet: str, texte: str, garder_pj: bool,
                      fichiers: list[UploadFile] | None):
    if mode not in ("repondre", "tous", "transferer"):
        raise HTTPException(422, "Mode inconnu")
    m, c = await _message_a_moi(db, mid, qui)
    ajoutees = await _fichiers(fichiers)
    brut = await _brut(db, c, m)
    entetes = reponse.lire_entetes(brut)
    origine = reponse.pieces_jointes(brut) if mode == "transferer" and garder_pj else []
    objet = objet or (reponse.objet_transfert(entetes["objet"] or m.objet) if mode == "transferer"
                      else reponse.objet_reponse(entetes["objet"] or m.objet))
    msg, tous = await _composer(db, qui, c, mode=mode, a=a, cc=cc, objet=objet, texte=texte,
                                pieces=origine + ajoutees, entetes=entetes)
    return m, c, msg, tous


def _noms_pieces(msg) -> list[str]:
    return [p.get_filename() or "" for p in msg.iter_attachments()]


async def _deposer(db, c, msg, tous: list[str], mode: str) -> dict:
    from services import audit
    try:
        dossier = await reponse.deposer_brouillon(db, c, msg)
    except reponse.ErreurReponse as e:
        raise HTTPException(502, str(e)) from e
    await audit.emit("mail_brouillon", "info", cible=c.adresse, message="Brouillon déposé dans la boîte",
                     detail={"mode": mode, "a": tous, "objet": str(msg["Subject"]), "dossier": dossier,
                             "pieces": _noms_pieces(msg)})
    return {"dossier": dossier}


async def _expedier(db, c, msg, tous: list[str], mode: str) -> str | None:
    """Journal AVANT l'envoi — qui, à qui, objet, noms des pièces, jamais le corps — : sans trace, pas d'envoi."""
    from services import audit
    if not c.smtp_hote:
        raise HTTPException(409, "Cette boîte n'a pas de serveur d'envoi (SMTP) : créez un brouillon, ou réglez "
                                 "l'envoi dans Paramètres › Mes boîtes.")
    detail = {"mode": mode, "de": c.adresse, "a": tous, "objet": str(msg["Subject"]),
              "message_id": str(msg["Message-ID"]), "pieces": _noms_pieces(msg)}
    await audit.emit_strict("mail_envoi", "info", cible=c.adresse, message="Mail envoyé depuis Matothèque",
                            detail=detail)
    try:
        return await reponse.envoyer(db, c, msg)
    except reponse.ErreurReponse as e:
        await audit.emit("mail_envoi", "error", cible=c.adresse, message=str(e)[:300], detail=detail)
        raise HTTPException(502, str(e)) from e


@router.post("/mail/messages/{mid}/reponse/brouillon", tags=["Mails"])
async def brouillon(mid: str, a: str = Form(..., min_length=3, max_length=2000), cc: str = Form("", max_length=2000),
                    objet: str = Form("", max_length=1000), texte: str = Form("", max_length=reponse.REPONSE_MAX),
                    mode: str = Form("repondre"), garder_pj: bool = Form(True),
                    fichiers: list[UploadFile] = File([]),
                    db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Créer le brouillon » : déposé dans Brouillons, à relire et envoyer depuis le client mail."""
    _m, c, msg, tous = await _du_message(db, qui, mid, mode, a, cc, objet, texte, garder_pj, fichiers)
    return await _deposer(db, c, msg, tous, mode)


@router.post("/mail/messages/{mid}/reponse/envoyer", tags=["Mails"])
async def envoyer(mid: str, a: str = Form(..., min_length=3, max_length=2000), cc: str = Form("", max_length=2000),
                  objet: str = Form("", max_length=1000), texte: str = Form("", max_length=reponse.REPONSE_MAX),
                  mode: str = Form("repondre"), garder_pj: bool = Form(True),
                  fichiers: list[UploadFile] = File([]),
                  db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Envoyer maintenant » (décision R-2 : sans confirmation de plus). Une RÉPONSE fait passer le mail
    d'origine « traité » ; un transfert ne change pas son statut."""
    m, c, msg, tous = await _du_message(db, qui, mid, mode, a, cc, objet, texte, garder_pj, fichiers)
    copie = await _expedier(db, c, msg, tous, mode)
    if mode in ("repondre", "tous"):
        m.statut, m.statut_par, m.statut_le = "traite", qui.id, datetime.now(timezone.utc)
        await db.commit()
    log.info("Mail envoyé", mode=mode, compte=str(c.id), mail=str(m.id), destinataires=len(tous))
    return {"envoye": True, "copie": copie, "mail": _message_dict(m, await _noms(db, {m.statut_par}))}


# ─── Nouveau mail, depuis une boîte ──────────────────────────────────────────────────────

@router.get("/mail/comptes/{cid}/nouveau", tags=["Mails"])
async def preparer_nouveau(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    c = await _la_mienne(db, cid, qui)
    return {"mode": "nouveau", "a": "", "cc": "", "objet": "", "pieces_origine": [],
            **_boite(c, await _personne(db, qui))}


async def _nouveau(db, qui, cid: str, a: str, cc: str, objet: str, texte: str, fichiers):
    c = await _la_mienne(db, cid, qui)
    pieces = await _fichiers(fichiers)
    msg, tous = await _composer(db, qui, c, mode="nouveau", a=a, cc=cc, objet=objet, texte=texte, pieces=pieces,
                                entetes={})
    return c, msg, tous


@router.post("/mail/comptes/{cid}/nouveau/brouillon", tags=["Mails"])
async def brouillon_nouveau(cid: str, a: str = Form(..., min_length=3, max_length=2000),
                            cc: str = Form("", max_length=2000), objet: str = Form("", max_length=1000),
                            texte: str = Form("", max_length=reponse.REPONSE_MAX),
                            fichiers: list[UploadFile] = File([]),
                            db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Nouveau mail → Brouillons de la boîte."""
    c, msg, tous = await _nouveau(db, qui, cid, a, cc, objet, texte, fichiers)
    return await _deposer(db, c, msg, tous, "nouveau")


@router.post("/mail/comptes/{cid}/nouveau/envoyer", tags=["Mails"])
async def envoyer_nouveau(cid: str, a: str = Form(..., min_length=3, max_length=2000),
                          cc: str = Form("", max_length=2000), objet: str = Form("", max_length=1000),
                          texte: str = Form("", max_length=reponse.REPONSE_MAX),
                          fichiers: list[UploadFile] = File([]),
                          db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Nouveau mail, envoyé par le SMTP de la boîte, journalisé."""
    c, msg, tous = await _nouveau(db, qui, cid, a, cc, objet, texte, fichiers)
    copie = await _expedier(db, c, msg, tous, "nouveau")
    log.info("Nouveau mail envoyé", compte=str(c.id), destinataires=len(tous))
    return {"envoye": True, "copie": copie}
