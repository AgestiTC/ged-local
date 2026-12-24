"""
API — archiver un mail dans la GED (plan mails-ecrire-boite, étape 2).

- `GET  /api/mail/messages/{mid}/archivage` : l'état d'archivage du mail, le dossier proposé (à côté des pièces
  jointes rangées, sinon sous la racine réglée — B7) et le nom proposé.
- `POST /api/mail/messages/{mid}/archiver` : le `.eml` est relu sur la boîte, examiné par l'antivirus, écrit dans le
  dossier, indexé (tâche de fond `mail_archiver`). Dossier : celui d'un profil de rangement (`profil_id` + `dossier`,
  comme une pièce), un dossier sous la proposition (`dossier`), ou la proposition elle-même. Déjà archivé : 409.
- `POST /api/mail/archives/{aid}/annuler` : le fichier part en quarantaine `DOUBLON-MATOTEQUE`, la fiche est retirée.
Seules mes boîtes ; rien n'est écrit dans la boîte.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.mail import MailArchive, MailCompte
from services.acces import exiger_utilisateur_mail as exiger_utilisateur
from services.mail import archive
from services.mail.proprietaire import message_a_moi

log = get_logger(__name__)
router = APIRouter()


class ArchiverIn(BaseModel):
    profil_id: str | None = None
    dossier: str | None = Field(default=None, max_length=1000)
    nom: str | None = Field(default=None, max_length=200)


@router.get("/mail/messages/{mid}/archivage", tags=["Mails"])
async def archivage(mid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """L'archive du mail (ou None), le dossier proposé et d'où il vient, le nom proposé, la racine réglée."""
    m, _c = await message_a_moi(db, mid, qui)
    a = await archive.archive_du_mail(db, m)
    dossier, origine = await archive.dossier_propose(db, m)
    return {"archive": archive.archive_dict(a) if a and a.statut != "annule" else None,
            "dossier_propose": dossier, "origine": origine, "nom_propose": archive.nom_eml(m),
            "racine_reglee": bool(archive.racine_reglee())}


async def _dossier_choisi(db: AsyncSession, qui, m, body: ArchiverIn) -> str:
    """Le dossier où écrire, contrôlé : profil (liste fermée), sous la proposition, ou la proposition."""
    if body.profil_id:
        from services.mail import pieces
        try:
            _profil, d = await pieces.profil_et_dossier(db, qui.id, body.profil_id, body.dossier)
        except LookupError as e:
            raise HTTPException(404, str(e)) from e
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        return d
    propose, _origine = await archive.dossier_propose(db, m)
    if body.dossier and body.dossier.strip():
        d = body.dossier.strip().replace("\\", "/").rstrip("/")
        if not archive.dossier_autorise(d, pieces=await archive.dossier_des_pieces(db, m), racine=archive.racine_reglee()):
            raise HTTPException(400, "Ce dossier n'est ni à côté des pièces jointes de ce mail, ni sous la racine "
                                     "d'archivage : choisissez-le dans un profil de rangement.")
        return d
    if not propose:
        raise HTTPException(409, "Aucun dossier proposé : réglez la racine d'archivage (Paramètres › Communication) "
                                 "ou choisissez un dossier de rangement.")
    return propose


@router.post("/mail/messages/{mid}/archiver", status_code=202, tags=["Mails"])
async def archiver(mid: str, body: ArchiverIn | None = None, db: AsyncSession = Depends(get_db),
                   qui=Depends(exiger_utilisateur)) -> dict:
    """Archive le mail dans la GED (tâche de fond). 409 s'il l'est déjà ou si l'archivage est en cours."""
    from services import job_worker
    body = body or ArchiverIn()
    m, c = await message_a_moi(db, mid, qui)
    a = await archive.archive_du_mail(db, m)
    if a is not None and a.statut == "archive":
        raise HTTPException(409, {"message": "Ce mail est déjà archivé dans la GED.", "archive": archive.archive_dict(a)})
    if a is not None and a.statut == "en_cours":
        raise HTTPException(409, {"message": "L'archivage de ce mail est déjà en cours.", "archive": archive.archive_dict(a)})
    dossier = await _dossier_choisi(db, qui, m, body)
    nom = body.nom.strip() if body.nom and body.nom.strip() else None
    if nom and not nom.lower().endswith(".eml"):
        nom += ".eml"
    a = archive.preparer(db, a, c, m, dossier=dossier, nom=nom)
    await db.flush()
    job_id = await job_worker.enqueue(db, archive.TYPE_JOB, {"archive_id": str(a.id)})
    await db.commit()
    log.info("Archivage d'un mail demandé", archive=str(a.id), mail=mid, dossier=dossier, job=job_id)
    return {"archive": archive.archive_dict(a), "job_id": job_id}


async def _mon_archive(db: AsyncSession, aid: str, qui) -> MailArchive:
    try:
        a = await db.get(MailArchive, uuid.UUID(aid))
    except ValueError:
        a = None
    c = await db.get(MailCompte, a.compte_id) if a else None
    if a is None or c is None or c.utilisateur_id != qui.id:
        raise HTTPException(404, "Archive introuvable")
    return a


@router.post("/mail/archives/{aid}/annuler", tags=["Mails"])
async def annuler(aid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Défait l'archivage : fichier en quarantaine à côté de son dossier (journalisé), fiche retirée."""
    a = await _mon_archive(db, aid, qui)
    try:
        await archive.annuler(db, a)
    except archive.ErreurArchive as e:
        raise HTTPException(409, str(e)) from e
    except (RuntimeError, ValueError) as e:
        raise HTTPException(502, f"Impossible de mettre le fichier en quarantaine : {e}") from e
    await db.commit()
    return {"archive": archive.archive_dict(a)}
