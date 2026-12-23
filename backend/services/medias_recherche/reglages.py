"""Le lycostorrent réglé dans Matothèque : lire le connecteur, ouvrir un client (étape 6)."""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.medias_recherche import LycoConnecteur
from services import crypto
from services.medias_recherche import client
from services.medias_recherche.client import ClientLyco, ErreurLyco


async def connecteur(db: AsyncSession) -> LycoConnecteur | None:
    return (await db.execute(select(LycoConnecteur).order_by(LycoConnecteur.created_at).limit(1))).scalars().first()


@asynccontextmanager
async def ouvrir(c: LycoConnecteur) -> AsyncIterator[ClientLyco]:
    if not c.cle_chiffree:
        raise ErreurLyco("Aucune clé d'API enregistrée pour lycostorrent.")
    try:
        cle = crypto.decrypt(c.cle_chiffree)
    except Exception as e:  # noqa: BLE001 — clé de chiffrement changée : il faut ressaisir la clé d'API
        raise client.CleRefusee("Clé d'API illisible : ressaisis-la dans Paramètres › Intégrations › "
                                "Téléchargements (partie lycostorrent).") from e
    async with ClientLyco(c.url, cle) as lyco:
        yield lyco


def etat_de(e: Exception) -> str:
    """L'état court du connecteur après une erreur (affiché à l'écran)."""
    if isinstance(e, client.LycoInjoignable):
        return "injoignable"
    if isinstance(e, client.CleRefusee):
        return "refuse"
    return f"erreur : {e}"
