"""
Échecs récents — le chiffre du bandeau rouge du menu « Tâches »
===============================================================
Compte les TRAVAUX encore en échec, pas les essais ratés : une note relancée toutes les 30 minutes
pendant une panne donnait « 45 échecs » pour un seul problème, encore affichés une fois réparé (21/12/2026).

  - deux échecs du même travail (même type, même objet) comptent pour un ;
  - un travail réussi APRÈS son dernier échec ne compte plus.

L'objet visé est `document_id` s'il existe, sinon les paramètres du job sans ceux qui changent à chaque essai.
"""

import json
from datetime import datetime

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from models.job import Job

# Paramètres qui varient d'un essai à l'autre sans changer l'objet du travail.
_VARIABLES = frozenset({
    "correlation_id", "proprietaire", "proprietaire_role", "origine", "auto", "force", "model", "a_trier",
})
# Même travail demandé à la main ou par lot : une réussite de l'un répare l'échec de l'autre.
_MEME_TRAVAIL = {
    "remarkable_lecture_directe": "remarkable_transcription",
    "scan_proposition_direct": "scan_proposition",
    "mail_pj_direct": "mail_pj",
}
# Garde-fou : le résumé est relu toutes les 2,5 s, une rafale d'échecs ne doit pas tout charger.
_MAX_LIGNES = 1000


def _travail(type_: str, parametres: dict | None) -> tuple[str, str]:
    objet = {k: v for k, v in (parametres or {}).items() if k not in _VARIABLES}
    return _MEME_TRAVAIL.get(type_, type_), json.dumps(objet, sort_keys=True, default=str)


def _variantes(types: set[str]) -> set[str]:
    communs = {_MEME_TRAVAIL.get(t, t) for t in types}
    return communs | {t for t, commun in _MEME_TRAVAIL.items() if commun in communs}


async def _avec_document(db: AsyncSession, depuis: datetime) -> int:
    """En SQL de bout en bout : une panne d'IA peut mettre des milliers de documents en échec."""
    reussi = aliased(Job)
    fin = func.coalesce(Job.completed_at, Job.created_at)
    travaux = select(Job.type, Job.document_id).where(
        _en_echec(depuis), Job.document_id.is_not(None),
        ~exists().where(reussi.document_id == Job.document_id, reussi.type == Job.type,
                        reussi.statut == "completed", reussi.completed_at > fin),
    ).distinct().subquery()
    return (await db.execute(select(func.count()).select_from(travaux))).scalar() or 0


async def _sans_document(db: AsyncSession, depuis: datetime) -> int:
    fin = func.coalesce(Job.completed_at, Job.created_at)
    lignes = (await db.execute(
        select(Job.type, Job.parametres, fin).where(_en_echec(depuis), Job.document_id.is_(None))
        .order_by(fin.desc()).limit(_MAX_LIGNES)
    )).all()
    if not lignes:
        return 0
    dernier_echec: dict[tuple[str, str], datetime] = {}
    for type_, parametres, quand in lignes:   # du plus récent au plus ancien : le premier vu est le dernier échec
        dernier_echec.setdefault(_travail(type_, parametres), quand)
    reussites = (await db.execute(
        select(Job.type, Job.parametres, Job.completed_at).where(
            Job.statut == "completed", Job.document_id.is_(None),
            Job.type.in_(_variantes({t for t, _, _ in lignes})),
            Job.completed_at > min(dernier_echec.values()),
        )
    )).all()
    for type_, parametres, quand in reussites:
        cle = _travail(type_, parametres)
        if cle in dernier_echec and quand > dernier_echec[cle]:
            del dernier_echec[cle]
    return len(dernier_echec)


def _en_echec(depuis: datetime):
    return and_(Job.statut == "failed", or_(
        Job.completed_at >= depuis, and_(Job.completed_at.is_(None), Job.created_at >= depuis)))


async def compter(db: AsyncSession, depuis: datetime) -> int:
    """Nombre de travaux en échec depuis `depuis` et pas réussis entre-temps."""
    return await _avec_document(db, depuis) + await _sans_document(db, depuis)
