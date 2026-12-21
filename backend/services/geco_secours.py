"""
Relais vers IA GECO quand la carte de PC-GAME est saturée (accord de Thomas, 21/12/2026)
========================================================================================
`bascule_geco` traite PC-GAME ARRÊTÉ (état en base, toutes les demandes). Ici PC-GAME tourne mais ne peut
pas prendre CETTE demande : elle seule est renvoyée à GECO, la suivante réessaie d'abord en local.

Qui : une demande interactive d'une session administrateur, en modèle « Auto » (`ModeleResolu.secours`, posé
par `modeles_externes.resoudre_modele_interactif` ; `secours_geco` dans les paramètres d'un job). Jamais : un
modèle local choisi à la main, un courrier, un autre compte, un traitement de fond, un embedding, une image.

Comment : l'appel local porte `X-AI-Sortie: geco-si-besoin` (« préviens-moi vite », n'autorise aucune sortie) ;
l'AIGUILLEUR peut alors répondre 503 tout de suite (`code: a_renvoyer`, cause dans `X-Aiguilleur-Refus`). Tout
502, 503 ou 504 reçu AVANT le premier mot est relayé : l'appel local est déjà abandonné, le rejouer ou échouer
après cinq minutes serait pire. L'envoi vers GECO passe par le chemin habituel (`_preparer_geco`) : verrous relus en base et
trace écrite avant l'envoi. Même interrupteur que la bascule automatique (`geco_bascule_auto`).

Transcription d'un enregistrement PLAUD demandée à l'écran (accord de Thomas sur les sons, 21/12/2026) : Voxtral ne
refuse pas quand la carte est pleine, il ralentit jusqu'à l'arrêt. C'est `transcription_service` qui borne l'attente
et demande `garde_transcription`.
"""
from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

import httpx

from logger import get_logger
from services import bascule_geco, runtime_config
from services.carte_occupee import CarteOccupee

log = get_logger(__name__)

ENTETE = {"X-AI-Sortie": "geco-si-besoin"}
STATUTS = frozenset({502, 503, 504})


@dataclass
class Secours:
    """Autorisation de relais du contexte courant. `utilise` : la demande est partie chez GECO ; `motif` : pourquoi."""
    origine: str
    utilise: bool = False
    motif: str = ""


_SECOURS: ContextVar[Secours | None] = ContextVar("secours_geco", default=None)


@contextmanager
def ouvrir(origine: str) -> Iterator[Secours]:
    """Autorise le relais le temps du bloc (route interactive ou job marqué, comme `sortie_geco_autorisee`)."""
    secours = Secours(origine)
    jeton = _SECOURS.set(secours)
    try:
        yield secours
    finally:
        try:
            _SECOURS.reset(jeton)
        except ValueError:   # générateur repris dans un autre contexte : on referme quand même
            _SECOURS.set(None)


def _usage_de_fond() -> bool:
    from services.ollama_contexte import _USAGE_IA
    from services.ollama_service import USAGES_DE_FOND
    return _USAGE_IA.get() in USAGES_DE_FOND


def entetes() -> dict[str, str]:
    """En-tête à joindre à l'appel local ; vide quand le relais n'est pas ouvert."""
    return dict(ENTETE) if _SECOURS.get() is not None and not _usage_de_fond() else {}


def _statut(exc: Exception) -> int | None:
    return exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None


def _motif(exc: Exception) -> str:
    """« pc_game_injoignable » (502, ou cause dite par l'AIGUILLEUR) ou « carte_saturee » (journal d'activité)."""
    cause = exc.response.headers.get("X-Aiguilleur-Refus", "") if isinstance(exc, httpx.HTTPStatusError) else ""
    return "pc_game_injoignable" if _statut(exc) == 502 or cause in ("sonde", "connexion") else "carte_saturee"


def refus_rapide(exc: Exception) -> bool:
    """Un 503 a pu être provoqué par notre en-tête : sans GECO disponible, on redemande en local sans lui."""
    return _statut(exc) == 503


async def permis_en_base() -> bool:
    """Interrupteur coché et pas de refus manuel (« IA LOCAL » cliqué pendant une bascule), lus EN BASE. Doute = non."""
    try:
        from sqlalchemy import select

        from database import AsyncSessionLocal
        from models.config import Config
        async with AsyncSessionLocal() as db:
            lignes = {c: v for c, v in (await db.execute(select(Config.cle, Config.valeur).where(
                Config.cle.in_((bascule_geco.CLE_ACTIVE, bascule_geco.CLE_RELEVES))))).all()}
        return (bascule_geco._active(lignes.get(bascule_geco.CLE_ACTIVE))
                and (lignes.get(bascule_geco.CLE_RELEVES) or "").strip() != bascule_geco.REFUS)
    except Exception as e:  # noqa: BLE001
        log.error("Lecture du réglage de relais GECO impossible — reste local", erreur=type(e).__name__)
        return False


async def relais(exc: Exception) -> tuple[Secours, str] | None:
    """`(autorisation, modèle GECO)` si l'échec `exc` de l'appel local doit être relayé, sinon None."""
    secours = _SECOURS.get()
    if secours is None or _usage_de_fond() or not (isinstance(exc, CarteOccupee) or _statut(exc) in STATUTS):
        return None
    if not await permis_en_base() or not await bascule_geco.geco_pret():
        log.warning("PC-GAME ne prend pas la demande, relais IA GECO indisponible", origine=secours.origine, statut=_statut(exc))
        return None
    from services.modeles_externes import est_embedding
    from services.ollama_erreurs import est_geco
    modele = runtime_config.effective("geco_modele").strip()
    if not est_geco(modele) or est_embedding(modele):
        return None
    secours.utilise, secours.motif = True, _motif(exc)
    log.warning("Demande relayée par IA GECO", motif=secours.motif, origine=secours.origine, statut=_statut(exc), modele=modele)
    await _annoncer(modele)
    return secours, modele


async def garde_transcription() -> Callable[[], Awaitable[str | None]] | None:
    """Garde à relire avant chaque part envoyée à GECO (motif de refus, ou None), si la tâche courante peut être relayée ;
    sinon None : la transcription locale garde alors tout son temps."""
    from services.ollama_service import authentification_en_base
    if (_SECOURS.get() is None or not runtime_config.effective("transcription_geco_modele").strip()
            or not await permis_en_base() or not await bascule_geco.geco_pret()):
        return None

    async def garde() -> str | None:
        if await permis_en_base() and await authentification_en_base():
            return None
        return "Le passage automatique sur IA GECO a été coupé entre-temps : la suite n'est pas envoyée."
    return garde


async def noter_transcription(motif: str) -> None:
    """La transcription en cours passe chez GECO."""
    secours = _SECOURS.get()
    if secours is None:
        return
    secours.utilise, secours.motif = True, motif
    modele = runtime_config.effective("transcription_geco_modele").strip()
    log.warning("Transcription relayée par IA GECO", motif=motif, origine=secours.origine, modele=modele)
    await _annoncer(modele)


def annuler_transcription() -> None:
    """GECO n'a rien rendu : le texte sera entièrement local."""
    if (secours := _SECOURS.get()) is not None:
        secours.utilise = False


def utilise() -> bool:
    return (secours := _SECOURS.get()) is not None and secours.utilise


ANNONCE_S = 3600.0
_derniere_annonce = float("-inf")


async def _annoncer(modele: str) -> None:
    """Cloche des administrateurs, au plus une fois par heure et par processus. Un échec ne bloque pas la demande."""
    global _derniere_annonce
    if time.monotonic() - _derniere_annonce < ANNONCE_S:
        return
    _derniere_annonce = time.monotonic()
    try:
        from database import AsyncSessionLocal
        from services.notifier import Evenement, notifier
        async with AsyncSessionLocal() as db:
            await notifier(db, Evenement(
                type="ia_bascule_geco", cle="ia_saturation_geco", titre="PC-GAME occupé : IA GECO a pris le relais",
                contenu=f"PC-GAME ne pouvait pas prendre ta demande : elle est partie sur IA GECO ({modele}). Les "
                        "suivantes essaient toujours PC-GAME d'abord.", lien="/settings?section=set-services"))
            await db.commit()
    except Exception as e:  # noqa: BLE001
        log.warning("Notification du relais IA GECO impossible", erreur=type(e).__name__)
