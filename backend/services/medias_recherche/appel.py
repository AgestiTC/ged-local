"""
Ce que les routeurs /api/medias partagent (recherche, étape 6-7a ; nouveautés, découvrir, veille, étape 7b)
==========================================================================================================
Hors des routeurs (un routeur n'en importe pas un autre) et sans HTTPException (règle de tests/test_architecture.py) :
les refus sont des `ErreurMetier`, traduites en réponse HTTP par le gestionnaire de main.py.
"""
from __future__ import annotations

import re
from typing import Annotated, Any, Awaitable, Callable

from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from services.erreurs_metier import ErreurMetier, Conflit, Introuvable
from services.medias_recherche import client, possession, reglages

log = get_logger(__name__)

PAS_REGLE = "Règle d'abord lycostorrent dans Paramètres › Intégrations › Recherche de médias."
IdSimple = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_\-][A-Za-z0-9_.\-]{0,49}$")]   # tracker, client ou module : jamais « . » ni « .. »


class DestinationIn(BaseModel):
    """Où envoyer : le client torrent de lycostorrent et, si on veut, une catégorie."""
    client_id: IdSimple
    categorie: str | None = Field(default=None, max_length=100)

    @field_validator("categorie")
    @classmethod
    def _categorie(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if v and not re.fullmatch(r"[\w .\-]{1,100}", v):       # ni « / » ni « \\ » ni caractère de contrôle
            raise ValueError("Catégorie illisible : lettres, chiffres, espace, point, tiret.")
        return v or None


async def _noter_ok(db: AsyncSession, c) -> None:
    """N'écrit que sur changement : la lecture d'une recherche revient toutes les 2 s."""
    if c.dernier_etat != "ok":
        c.dernier_etat = "ok"
        await db.commit()


async def agir(db: AsyncSession, quoi: str, fn: Callable[[client.ClientLyco], Awaitable[Any]], *,
               liberer_session: bool = False) -> Any:
    """Un appel à lycostorrent. Une panne ou un refus est rendu lisiblement (502), jamais une page blanche.
    `liberer_session` : pour un appel LONG (vérifier une veille, jusqu'à 3 min), la transaction SQL ouverte par la lecture
    du connecteur est terminée AVANT l'appel (la connexion retourne au pool pendant l'attente)."""
    c = await reglages.connecteur(db)
    if c is None:
        raise Conflit(PAS_REGLE)
    try:
        async with reglages.ouvrir(c) as lyco:
            if liberer_session:
                await db.commit()           # `expire_on_commit=False` : `c` reste lisible après
            resultat = await fn(lyco)
    except ErreurMetier:
        # Refus fonctionnel (404, 409, 410, 422…) levé APRÈS une réponse de lycostorrent : il répond, l'état est « ok ».
        await _noter_ok(db, c)
        raise
    except client.ErreurLyco as e:
        c.dernier_etat = reglages.etat_de(e)
        await db.commit()
        log.info("lycostorrent : appel refusé", action=quoi, etat=c.dernier_etat.split(" :")[0])
        raise ErreurMetier(str(e), 502) from e
    await _noter_ok(db, c)
    return resultat


async def confier_au_client(lyco: client.ClientLyco, lien: str, client_id: str, categorie: str | None) -> str:
    """Confie `lien` au client torrent et rend le nom du client ; les erreurs deviennent des réponses HTTP lisibles.
    Partagé par la recherche, les Nouveautés et Découvrir."""
    refus: ErreurMetier | None = None
    try:
        return await lyco.envoyer(lien, client_id, categorie)
    except client.ClientIntrouvable as e:
        refus = Introuvable(str(e))
    except (client.EnvoiRefuse, client.EnvoiIncertain) as e:
        refus = ErreurMetier(str(e), 502)
    # Levée HORS du `except` : ni __cause__ ni __context__, donc rien du lien ne survit dans la chaîne d'exceptions.
    raise refus


async def etat_plex(db: AsyncSession, possedes: possession.Possedes | None) -> str:
    if possedes is not None:
        return "ok"
    try:
        return await possession.etat_plex(db)
    except Exception:  # noqa: BLE001
        return "indisponible"


async def possedes_et_etat(db: AsyncSession) -> tuple[possession.Possedes | None, str]:
    """Le cache Plex de Matothèque (jamais Plex en direct) et son état. Un défaut de cache ne bloque jamais la lecture."""
    try:
        p = await possession.charger(db)
    except Exception:  # noqa: BLE001
        log.warning("Cache Plex illisible", exc_info=True)
        await db.rollback()
        p = None
    return p, await etat_plex(db, p)
