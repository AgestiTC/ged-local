"""
Pièces jointes des mails à ranger — plan mails-tri-pj, M5
=========================================================
La liste des PJ utiles et la proposition de l'IA locale (`services/mail/pieces.py`), puis les gestes :
« Ranger » (dossier et nom proposés, ou choisis dans la liste fermée des profils de la personne),
« Valider les PJ sûres (N) », « Ignorer », « Reproposer ». Rien n'est écrit dans la boîte ; rien
n'est écrit dans un dossier sans un de ces clics. Une boîte est personnelle : on ne voit que les siennes.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.mail import MailCompte, MailMessage, MailPiece
from models.scan import ScanProfil
from services.acces import exiger_utilisateur_mail as exiger_utilisateur
from services import scan_proposition, scan_service
from services.mail import pieces

router = APIRouter()
log = get_logger(__name__)

ETATS = {
    "a_ranger": ("a_proposer", "a_ranger", "en_cours", "refuse"),
    "range": ("range",),
    "ignore": ("ignore",),
}


def _dict(p: MailPiece, seuil: float) -> dict:
    return {
        "id": str(p.id), "compte_id": str(p.compte_id), "mail_id": str(p.mail_id) if p.mail_id else None,
        "nom": p.nom, "type": p.type, "taille": p.taille, "expediteur": p.expediteur, "objet": p.objet,
        "date_mail": p.date_mail.isoformat() if p.date_mail else None, "statut": p.statut,
        "proposition": p.proposition, "erreur": p.erreur,
        "document_id": str(p.document_id) if p.document_id else None, "chemin": p.chemin,
        "range_le": p.range_le.isoformat() if p.range_le else None,
        "sure": pieces.est_sure(p, seuil),
    }


async def _mes_comptes(db: AsyncSession, qui, compte_id: str | None = None) -> list:
    ids = list((await db.execute(select(MailCompte.id).where(MailCompte.utilisateur_id == qui.id))).scalars().all())
    if compte_id:
        try:
            cid = uuid.UUID(compte_id)
        except ValueError:
            cid = None
        if cid not in ids:
            raise HTTPException(404, "Boîte introuvable")
        ids = [cid]
    return ids


async def _ma_piece(db: AsyncSession, pid: str, qui) -> tuple[MailPiece, MailCompte]:
    try:
        p = await db.get(MailPiece, uuid.UUID(pid))
    except ValueError:
        p = None
    c = await db.get(MailCompte, p.compte_id) if p else None
    if p is None or c is None or c.utilisateur_id != qui.id:
        raise HTTPException(404, "Pièce jointe introuvable")
    return p, c


@router.get("/mail/pieces", tags=["Mails"])
async def lister(compte_id: str | None = None, mail_id: str | None = None, etat: str = "a_ranger",
                 db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Les PJ de mes boîtes : à ranger (défaut), rangées ou ignorées ; `mail_id` = celles d'un mail (tous états)."""
    if etat not in ETATS and etat != "tout":
        raise HTTPException(422, "État inconnu")
    ids = await _mes_comptes(db, qui, compte_id)
    seuil = scan_proposition.seuil_sure()
    if not ids:
        return {"pieces": [], "seuil": seuil, "sures": 0}
    q = select(MailPiece).where(MailPiece.compte_id.in_(ids))
    if mail_id:
        try:
            q = q.where(MailPiece.mail_id == uuid.UUID(mail_id))
        except ValueError:
            raise HTTPException(422, "Mail inconnu")
    elif etat == "a_ranger":
        # Seulement les PJ d'un mail encore dans la vue (jamais celles d'un mail jugé indésirable depuis).
        q = q.join(MailMessage, pieces.vue_pieces(MailMessage, MailPiece)).where(MailPiece.statut.in_(ETATS[etat]))
    elif etat != "tout":
        q = q.where(MailPiece.statut.in_(ETATS[etat]))
    lignes = (await db.execute(q.order_by(MailPiece.date_mail.desc().nullslast(), MailPiece.partie).limit(300))).scalars().all()
    sortie = [_dict(p, seuil) for p in lignes]
    return {"pieces": sortie, "seuil": seuil, "sures": sum(1 for p in sortie if p["sure"])}


@router.get("/mail/pieces/destinations", tags=["Mails"])
async def destinations(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """La liste fermée où ranger : mes profils de rangement (les miens + les partagés) et leurs dossiers."""
    profils, dossiers = await pieces.contexte_rangement(db, qui.id)
    return {"profils": [{"id": str(p.id), "nom": p.nom, "dossiers": dossiers.get(str(p.id)) or []} for p in profils]}


class RangerIn(BaseModel):
    profil_id: str | None = None
    dossier: str | None = Field(default=None, max_length=1000)
    nom: str | None = Field(default=None, max_length=200)


async def _profil_et_dossier(db: AsyncSession, utilisateur_id, profil_id: str, dossier: str | None):
    """Le profil (visible par la personne) et le dossier, vérifié SOUS celui du profil. 400/404 sinon."""
    try:
        profil = await db.get(ScanProfil, uuid.UUID(profil_id))
    except ValueError:
        profil = None
    if profil is None or not scan_proposition.profils_visibles([profil], utilisateur_id):
        raise HTTPException(404, "Profil introuvable")
    try:
        base = scan_service.resoudre_destination(
            profil.destination, utilisateur=await scan_service.identifiant_utilisateur(db, utilisateur_id))
    except ValueError as e:
        raise HTTPException(400, str(e))
    d = (dossier or "").strip().replace("\\", "/").rstrip("/") or base
    if not scan_service.dans_dossier(d, base):
        raise HTTPException(400, f"Ce dossier n'est pas dans celui du profil « {profil.nom} » ({base})")
    return profil, d


async def _mettre_en_rangement(db: AsyncSession, p: MailPiece, compte: MailCompte, body: RangerIn) -> str:
    """Contrôle le choix, garde la correction éventuelle (exemple pour l'IA), puis met la tâche en file."""
    from services import job_worker

    if p.statut not in ("a_proposer", "a_ranger"):
        raise HTTPException(409, {"range": "Cette pièce jointe est déjà rangée.",
                                  "en_cours": "Le rangement de cette pièce jointe est déjà en cours.",
                                  "refuse": "Pièce refusée par l'antivirus : elle ne sera pas rangée.",
                                  "ignore": "Pièce ignorée : reprenez-la d'abord."}.get(p.statut, "Pièce non rangeable"))
    if p.mail_id is None:
        raise HTTPException(409, "Le mail n'est plus dans la fenêtre relevée : la pièce ne peut plus être lue.")
    prop = p.proposition or {}
    params: dict = {"piece_id": str(p.id), "cible": p.nom}
    profil_id = body.profil_id or prop.get("profil_id")
    if profil_id:
        # Le dossier proposé ne vaut que pour le profil proposé : un autre profil part de son propre dossier.
        meme_profil = not body.profil_id or body.profil_id == prop.get("profil_id")
        profil, dossier = await _profil_et_dossier(db, compte.utilisateur_id, profil_id,
                                                   body.dossier or (prop.get("destination") if meme_profil else None))
        params.update({"profil_id": str(profil.id), "dossier": dossier, "nom": (body.nom or "").strip() or None})
        if prop.get("profil_id"):
            correction = scan_proposition.noter_correction(prop, profil_id=str(profil.id), profil_nom=profil.nom,
                                                           dossier=dossier, nom=params["nom"])
            if correction:
                p.correction = correction
    elif not prop.get("deja"):
        raise HTTPException(400, "Choisissez un profil de rangement et un dossier.")
    p.statut, p.erreur = "en_cours", None
    return await job_worker.enqueue(db, pieces.TYPE_RANGER, params)


@router.post("/mail/pieces/{pid}/ranger", status_code=202, tags=["Mails"])
async def ranger(pid: str, body: RangerIn | None = None, db: AsyncSession = Depends(get_db),
                 qui=Depends(exiger_utilisateur)) -> dict:
    """« Ranger cette PJ » : relue sur la boîte, examinée (ClamAV), écrite dans le dossier, indexée."""
    p, compte = await _ma_piece(db, pid, qui)
    job_id = await _mettre_en_rangement(db, p, compte, body or RangerIn())
    await db.commit()
    return {"piece_id": str(p.id), "job_id": job_id}


class IdsIn(BaseModel):
    ids: list[str] = Field(default_factory=list, max_length=300)


@router.post("/mail/pieces/ranger-sures", status_code=202, tags=["Mails"])
async def ranger_sures(body: IdsIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """
    « Valider les PJ sûres (N) » : range, d'un clic, les PJ AFFICHÉES dont la proposition passe le seuil
    réglé (celui des scans) sans document presque identique, et lie les copies exactes. Chaque PJ est
    recontrôlée ici ; une PJ qui ne passe pas est simplement laissée.
    """
    seuil = scan_proposition.seuil_sure()
    jobs, ignorees = [], 0
    for pid in dict.fromkeys(body.ids):
        try:
            p, compte = await _ma_piece(db, pid, qui)
        except HTTPException:
            ignorees += 1
            continue
        if not pieces.est_sure(p, seuil):
            ignorees += 1
            continue
        try:
            jobs.append({"piece_id": str(p.id), "job_id": await _mettre_en_rangement(db, p, compte, RangerIn())})
        except HTTPException:
            ignorees += 1
    await db.commit()
    log.info("PJ sûres validées", rangees=len(jobs), ignorees=ignorees, seuil=seuil)
    return {"jobs": jobs, "ignorees": ignorees}


class IgnorerIn(BaseModel):
    ignorer: bool = True


@router.post("/mail/pieces/{pid}/ignorer", tags=["Mails"])
async def ignorer(pid: str, body: IgnorerIn | None = None, db: AsyncSession = Depends(get_db),
                  qui=Depends(exiger_utilisateur)) -> dict:
    """« Ignorer » : la PJ sort de « PJ à ranger » (une pièce sans intérêt) ; « Reprendre » l'y remet."""
    body = body or IgnorerIn()
    p, _c = await _ma_piece(db, pid, qui)
    if p.statut in ("range", "en_cours"):
        raise HTTPException(409, "Cette pièce jointe est déjà rangée, ou en cours de rangement.")
    if body.ignorer:
        p.statut = "ignore"
    elif p.statut == "ignore":
        p.statut = "a_ranger" if (p.proposition or p.erreur) else "a_proposer"
    await db.commit()
    return _dict(p, scan_proposition.seuil_sure())


@router.post("/mail/pieces/{pid}/proposer", status_code=202, tags=["Mails"])
async def reproposer(pid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Reproposer » : l'IA LOCALE relit la pièce, en tâche directe (l'utilisateur attend)."""
    from services import job_worker
    p, _c = await _ma_piece(db, pid, qui)
    if p.statut not in ("a_proposer", "a_ranger"):
        raise HTTPException(409, "Seule une pièce jointe à ranger peut être reproposée.")
    deja =await _deja_en_file(db, str(p.id))
    job_id = None
    if not deja:
        p.statut, p.erreur = "a_proposer", None
        job_id = await job_worker.enqueue(db, pieces.TYPE_DIRECT, {"piece_id": str(p.id), "cible": p.nom})
    await db.commit()
    return {"piece_id": str(p.id), "job_id": job_id, "deja_en_file": deja}


async def _deja_en_file(db: AsyncSession, piece_id: str) -> bool:
    """Une proposition directe déjà en file ou en cours pour cette pièce ? (pas de tâche en double)"""
    from models.job import Job
    rows = (await db.execute(select(Job.parametres).where(Job.type == pieces.TYPE_DIRECT,
                                                          Job.statut.in_(("pending", "running"))))).scalars().all()
    return any((r or {}).get("piece_id") == piece_id for r in rows)
