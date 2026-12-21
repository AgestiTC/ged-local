"""
Réglages du connecteur NetSight — une seule ligne `netsight_connecteur`, la clé déchiffrée à l'ouverture seulement.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.netsight import NetsightConnecteur
from services import crypto
from services.netsight import client


async def connecteur(db: AsyncSession) -> NetsightConnecteur | None:
    return (await db.execute(select(NetsightConnecteur).order_by(NetsightConnecteur.created_at).limit(1))).scalars().first()


def ouvrir(c: NetsightConnecteur) -> client.ClientNetsight:
    """Le client prêt : `async with ouvrir(c) as n:`. La clé déchiffrée ne vit que dans ce client."""
    return client.ClientNetsight(c.url, crypto.decrypt(c.cle_chiffree) if c.cle_chiffree else "")


def etat_de(e: Exception) -> str:
    """L'état court gardé en base (jamais la clé : les messages du client n'en portent pas)."""
    if isinstance(e, client.NetsightInjoignable):
        return "injoignable"
    if isinstance(e, client.CleRefusee):
        return "refuse"
    if isinstance(e, client.SansCle):
        return "sans_cle"
    return f"erreur : {e}"[:500]
