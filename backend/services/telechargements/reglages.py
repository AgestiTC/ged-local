"""
Le SeedMover réglé dans Matothèque : lire le connecteur, ouvrir un client, garder la session (étape 2)
=====================================================================================================
`async with ouvrir(db, c) as sm:` déchiffre le secret et la session ; en sortant, si SeedMover a ouvert une
nouvelle session, elle est rechiffrée dans la ligne (l'appelant engage la transaction). Ainsi les deux
processus de l'API et le worker partagent UNE session, et la limite de 5 connexions par minute tient.
"""
from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.telechargements import SeedmoverConnecteur
from services import crypto
from services.telechargements import client
from services.telechargements.client import ClientSeedMover, ErreurSeedMover


async def connecteur(db: AsyncSession) -> SeedmoverConnecteur | None:
    return (await db.execute(select(SeedmoverConnecteur).order_by(SeedmoverConnecteur.created_at).limit(1))).scalars().first()


def _session(c: SeedmoverConnecteur) -> dict | None:
    if not c.session_chiffree:
        return None
    try:
        s = json.loads(crypto.decrypt(c.session_chiffree))
    except Exception:  # noqa: BLE001 — session illisible (clé changée…) : on en rouvrira une
        return None
    return s if isinstance(s, dict) else None


@asynccontextmanager
async def ouvrir(db: AsyncSession, c: SeedmoverConnecteur) -> AsyncIterator[ClientSeedMover]:
    if not c.secret_chiffre:
        raise ErreurSeedMover("Aucun secret enregistré pour SeedMover.")
    client = ClientSeedMover(c.url, mode=c.mode, compte=c.compte, secret=crypto.decrypt(c.secret_chiffre),
                             session=_session(c))
    try:
        async with client as sm:
            yield sm
    finally:
        if client.session_changee:
            c.session_chiffree = crypto.encrypt(json.dumps(client.session)) if client.session else None
            await db.flush()


def oublier_session(c: SeedmoverConnecteur) -> None:
    c.session_chiffree = None


def etat_de(e: Exception) -> str:
    """L'état court d'un connecteur après une erreur de SeedMover (affiché et relu par la relève)."""
    if isinstance(e, client.SeedMoverInjoignable):
        return "injoignable"
    if isinstance(e, client.IdentifiantsRefuses):
        return "refuse"
    if isinstance(e, client.TropDeConnexions):
        return "trop_de_connexions"
    return f"erreur : {e}"
