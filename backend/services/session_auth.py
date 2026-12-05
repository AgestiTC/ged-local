"""
Session courante — plan cohérence-structure, étape 11, lot C
============================================================
Lecture de la session du cookie (`session_valide`) et dépendance FastAPI `utilisateur_courant`,
sorties de `routers/auth.py` pour que le contrôle d'accès (`services/acces`) n'importe plus un routeur.

⚠️ Ce module n'importe JAMAIS `services.acces` (cycle) : `acces` s'appuie sur lui.
"""
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.auth import SessionAuth, Utilisateur
from services import oidc_service

COOKIE = "matotheque_session"
MAJ_ACTIVITE = timedelta(minutes=1)   # au plus une écriture d'activité par minute et par session


def utc(dt: datetime | None) -> datetime | None:
    """SQLite rend des dates naïves : on les lit comme UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


async def session_valide(request: Request, db: AsyncSession) -> tuple[SessionAuth, Utilisateur] | None:
    """Session du cookie si elle est valide ; sinon (expirée, compte bloqué) la supprime."""
    jeton = request.cookies.get(COOKIE)
    if not jeton:
        return None
    sid = oidc_service.hacher_jeton(jeton)
    # Une seule lecture jointe ; mises à jour et suppressions en SQL direct : pas d'erreur si un
    # logout (autre worker) a supprimé la session entre-temps.
    ligne = (await db.execute(
        select(SessionAuth, Utilisateur).join(Utilisateur, Utilisateur.id == SessionAuth.utilisateur_id)
        .where(SessionAuth.id == sid)
        # Rôle et blocage relus de la TABLE à chaque requête, jamais d'une copie déjà chargée par la session.
        .execution_options(populate_existing=True))).first()
    if ligne is None:
        return None
    sess, user = ligne
    now = oidc_service.maintenant()
    derniere = utc(sess.derniere_activite)
    inactif = now - derniere > timedelta(seconds=oidc_service.inactivite_s())
    if inactif or now >= utc(sess.expire_max) or user.bloque:
        await db.execute(delete(SessionAuth).where(SessionAuth.id == sid)
                         .execution_options(synchronize_session=False))
        await db.commit()
        return None
    if now - derniere >= MAJ_ACTIVITE:
        # Conditionnel : si un autre process vient de la rafraîchir, on n'écrit pas deux fois.
        await db.execute(update(SessionAuth).where(
            SessionAuth.id == sid, SessionAuth.derniere_activite < now - MAJ_ACTIVITE)
            .values(derniere_activite=now).execution_options(synchronize_session=False))
        await db.commit()
    return sess, user


async def utilisateur_courant(request: Request, db: AsyncSession = Depends(get_db)) -> Utilisateur | None:
    """Dépendance FastAPI : l'utilisateur de la session, ou None (ne lève jamais)."""
    r = await session_valide(request, db)
    return r[1] if r else None
