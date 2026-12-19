"""
Bascule AUTOMATIQUE sur IA GECO quand PC-GAME est arrêté (plan docs/plan-bascule-auto-geco.md, 19/12/2026)
=========================================================================================================

Thomas fait confiance à l'IA GECO : quand l'IA locale (Ollama de PC-GAME) ne répond plus, les demandes
INTERACTIVES de l'administrateur partent sur GECO sans qu'il ait à toucher au bouton, et reviennent au
local dès que PC-GAME est de retour.

Ce qui NE change PAS (verrous du 11/12/2026, toujours appliqués par `modeles_externes` et `ollama_service`) :
administrateur seul, demandes interactives seules ; les traitements de fond attendent PC-GAME, et les
embeddings ne changent jamais de modèle.

Fonctionnement :
  - le WORKER (un seul processus) relève l'état de l'IA locale toutes les `PERIODE_S` secondes
    (`/status` de l'AIGUILLEUR s'il est réglé, sinon Ollama lui-même) ;
  - `SEUIL` relevés « indisponible » de suite ⇒ bascule (si un modèle GECO est choisi et que la liste
    GECO répond) ; `SEUIL` relevés « disponible » de suite ⇒ retour. « inconnu » (passerelle muette) ne
    décide rien : ce n'est pas l'IA qui manque ;
  - l'état est EN BASE (`ia_bascule_auto` = horodatage de la bascule, vide sinon) : les deux processus
    de l'API le lisent (cache de 2 s), la barrière d'envoi le relit à chaque envoi ;
  - un choix MANUEL prime : bouton sur « IA GECO » ⇒ rien à faire ; clic sur « IA LOCAL » pendant une
    bascule ⇒ retour au local, et plus de bascule tant que PC-GAME n'a pas été revu « disponible »
    (relevés = « refus »).
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from services import runtime_config

log = get_logger(__name__)

CLE_ACTIVE = "geco_bascule_auto"
CLE_DEPUIS = "ia_bascule_auto"
CLE_RELEVES = "ia_bascule_releves"

DISPONIBLE = "disponible"
INDISPONIBLE = "indisponible"
INCONNU = "inconnu"

BASCULER = "basculer"
REVENIR = "revenir"
REFUS = "refus"

SEUIL = 2            # relevés consécutifs avant de décider (~40 s : la sonde de l'AIGUILLEUR tourne toutes les 20 s)
PERIODE_S = 20.0     # cadence des relevés du worker
DELAI_SONDE_S = 3.0
PARIS = ZoneInfo("Europe/Paris")

_VRAI = ("1", "true", "on", "yes", "oui")


# ─── Lecture de l'état (cache du processus : affichage et décision « Auto ») ─────────────────────────

def _active(valeur: str | None) -> bool:
    """Interrupteur : absent = défaut (activé)."""
    v = (valeur or "").strip().lower() or runtime_config.default_value(CLE_ACTIVE)
    return v in _VRAI


def active() -> bool:
    return _active(runtime_config.effective(CLE_ACTIVE))


def depuis() -> str:
    """Horodatage ISO (UTC) de la bascule automatique en cours, ou "" s'il n'y en a pas."""
    return runtime_config.effective(CLE_DEPUIS).strip() if active() else ""


def en_cours() -> bool:
    return bool(depuis())


def en_cours_d_apres(lignes: dict[str, str | None]) -> bool:
    """Même règle que `en_cours`, sur des valeurs lues EN BASE (barrière d'envoi). PURE."""
    return _active(lignes.get(CLE_ACTIVE)) and bool((lignes.get(CLE_DEPUIS) or "").strip())


def heure_locale(iso: str) -> str:
    """« 14:05 » (heure de Paris) d'un horodatage ISO ; "" s'il est illisible. PURE."""
    try:
        return datetime.fromisoformat(iso).astimezone(PARIS).strftime("%H:%M")
    except (TypeError, ValueError):
        return ""


# ─── Décision (PURE, testée) ────────────────────────────────────────────────────────────────────────

def _lire_releves(valeur: str) -> tuple[str, int]:
    v = (valeur or "").strip()
    if v == REFUS:
        return REFUS, 0
    sens, _, n = v.partition(":")
    if sens in ("down", "up") and n.isdigit():
        return sens, int(n)
    return "", 0


def decider(etat: str, releves: str, bascule_en_cours: bool) -> tuple[str, str | None]:
    """
    (nouveaux relevés, action) d'après l'état relevé. Action : `BASCULER`, `REVENIR` ou None.
    Le compteur est plafonné à `SEUIL` : une fois la décision possible, plus rien à écrire à chaque relevé.
    """
    sens, n = _lire_releves(releves)
    if etat not in (DISPONIBLE, INDISPONIBLE):
        return releves, None                       # « inconnu » : ni compté, ni décidé
    if sens == REFUS:                              # choix manuel « IA LOCAL » : on attend de revoir PC-GAME
        return ("up:1", None) if etat == DISPONIBLE else (REFUS, None)
    s = "down" if etat == INDISPONIBLE else "up"
    n = min(n + 1 if sens == s else 1, SEUIL)
    nouveaux = f"{s}:{n}"
    if s == "down" and not bascule_en_cours and n >= SEUIL:
        return nouveaux, BASCULER
    if s == "up" and bascule_en_cours and n >= SEUIL:
        return nouveaux, REVENIR
    return nouveaux, None


# ─── Relevé de l'IA locale ──────────────────────────────────────────────────────────────────────────

async def etat_ia_locale() -> str:
    """
    `disponible` | `indisponible` | `inconnu`. Avec l'AIGUILLEUR : son `/status` (règles du contrat :
    `etat` seulement, `perime` = inconnu, passerelle muette = inconnu). Sans : Ollama lui-même
    (connexion refusée = indisponible). Ne lève jamais.
    """
    from services.ollama_service import entetes_projet
    aiguilleur = runtime_config.effective("aiguilleur_url").strip()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(DELAI_SONDE_S), headers=entetes_projet()) as c:
            if aiguilleur:
                r = await c.get(aiguilleur.rstrip("/") + "/status")
                corps = r.json() if r.status_code == 200 else None
                if not isinstance(corps, dict) or corps.get("perime") is True:
                    return INCONNU
                return {"disponible": DISPONIBLE, "indisponible": INDISPONIBLE}.get(corps.get("etat"), INCONNU)
            url = runtime_config.effective("ollama_url").strip()
            if not url:
                return INCONNU
            r = await c.get(url.rstrip("/") + "/api/tags")
            return DISPONIBLE if r.status_code < 400 else INCONNU
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return INCONNU if aiguilleur else INDISPONIBLE
    except Exception:  # noqa: BLE001 — JSON illisible, lenteur… : on ne décide rien
        return INCONNU


async def geco_pret() -> bool:
    """Un modèle GECO est choisi ET figure dans la liste GECO, qui répond, ET l'authentification est active
    (sans elle la barrière d'envoi refuse tout : annoncer une bascule serait trompeur)."""
    from services import modeles_externes
    from services.ollama_service import authentification_en_base
    choisi = runtime_config.effective("geco_modele").strip()
    if not choisi or not await authentification_en_base():
        return False
    etat, externes = await modeles_externes.lire_externes()
    return etat == modeles_externes.ETAT_DISPONIBLE and any(m["name"] == choisi for m in externes)


# ─── Écritures (worker, et clic « IA LOCAL » côté API) ──────────────────────────────────────────────

async def _annoncer(db: AsyncSession, action: str, horodatage: str) -> None:
    """Une notification (cloche, administrateurs) et une ligne d'activité par bascule / retour."""
    from services import audit
    from services.notifier import Evenement, notifier
    modele = runtime_config.effective("geco_modele").strip()
    if action == BASCULER:
        titre = "PC-GAME arrêté : IA GECO prend le relais"
        contenu = (f"L'IA locale ne répond plus depuis {heure_locale(horodatage)}. Vos demandes (discussion, "
                   f"rapports, transcriptions demandées à l'écran) partent sur IA GECO ({modele}). Les traitements "
                   "de fond attendent le retour de PC-GAME.")
    else:
        titre = "PC-GAME revenu : retour à l'IA locale"
        contenu = "L'IA locale répond de nouveau : vos demandes repartent sur PC-GAME."
    await notifier(db, Evenement(type="ia_bascule_geco", cle="ia_bascule_geco", titre=titre, contenu=contenu,
                                 lien="/settings?section=set-services"))
    ancienne, nouvelle = ("local", "geco") if action == BASCULER else ("geco", "local")
    await audit.emit("ia_destination", "info", acteur="worker", cible="ia_destination",
                     message=f"Bascule automatique : {ancienne} → {nouvelle}",
                     detail={"ancienne": ancienne, "nouvelle": nouvelle, "geco_modele": modele, "auto": True})


async def annuler_par_choix(db: AsyncSession) -> None:
    """Clic « IA LOCAL » pendant une bascule automatique : retour au local, et plus de bascule tant que
    PC-GAME n'a pas été revu disponible. L'appelant fait `commit`."""
    await runtime_config.set_many(db, {CLE_DEPUIS: "", CLE_RELEVES: REFUS})
    log.warning("Bascule automatique sur IA GECO annulée par l'administrateur")


_prochain_releve = 0.0
_dernier_avertissement = 0.0
_prochain_essai_geco = 0.0
REESSAI_GECO_S = 120.0


async def tick(db: AsyncSession, *, forcer: bool = False) -> str | None:
    """
    Un relevé (au plus toutes les `PERIODE_S` s, sauf `forcer`), et la décision qui va avec. Rend l'action
    appliquée (`BASCULER`, `REVENIR`) ou None. Commit fait ici quand quelque chose change.
    """
    global _prochain_releve, _dernier_avertissement, _prochain_essai_geco
    maintenant = time.monotonic()
    if not forcer and maintenant < _prochain_releve:
        return None
    _prochain_releve = maintenant + PERIODE_S
    # Le cache du worker n'est relu que toutes les 10 s : un clic sur le bouton doit être vu tout de suite.
    await runtime_config.load(db, journal=False)

    depuis_en_base = runtime_config.effective(CLE_DEPUIS).strip()
    releves = runtime_config.effective(CLE_RELEVES).strip()
    manuel_geco = runtime_config.effective("ia_destination").strip().lower() == "geco"
    if not active() or manuel_geco:
        # Interrupteur coupé, ou bouton déjà sur « IA GECO » à la main : aucune bascule automatique.
        if depuis_en_base or releves:
            await runtime_config.set_many(db, {CLE_DEPUIS: "", CLE_RELEVES: ""})
            await db.commit()
            log.info("Bascule automatique sur IA GECO levée", interrupteur=active(), manuel_geco=manuel_geco)
        return None

    etat = await etat_ia_locale()
    nouveaux, action = decider(etat, releves, bool(depuis_en_base))
    if action == BASCULER:
        # GECO pas prêt : on ne le réinterroge qu'une fois toutes les `REESSAI_GECO_S` (la boucle du worker
        # ne doit pas attendre la liste GECO à chaque relevé).
        if maintenant < _prochain_essai_geco or not await geco_pret():
            if maintenant >= _prochain_essai_geco:
                _prochain_essai_geco = maintenant + REESSAI_GECO_S
            if maintenant - _dernier_avertissement > 600:
                _dernier_avertissement = maintenant
                log.warning("PC-GAME arrêté mais IA GECO indisponible (modèle non choisi, liste muette ou "
                            "authentification éteinte) : pas de bascule automatique")
            action = None
    valeurs: dict[str, str] = {}
    if action == BASCULER:
        valeurs[CLE_DEPUIS] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    elif action == REVENIR:
        valeurs[CLE_DEPUIS] = ""
    if nouveaux != releves:
        valeurs[CLE_RELEVES] = nouveaux
    if not valeurs:
        return None
    await runtime_config.set_many(db, valeurs)
    if action:
        await _annoncer(db, action, valeurs.get(CLE_DEPUIS) or depuis_en_base)
        log.warning("Bascule automatique de l'IA", action=action, etat_local=etat)
    await db.commit()
    return action


async def tick_worker() -> None:
    """Appelé par la boucle du worker : sa propre session, et JAMAIS d'exception (la file ne doit pas figer)."""
    if time.monotonic() < _prochain_releve:
        return
    try:
        from database import AsyncSessionLocal
        async with AsyncSessionLocal() as db:
            await tick(db)
    except Exception as e:  # noqa: BLE001
        log.warning("Relevé de la bascule automatique IA GECO impossible", erreur=str(e) or type(e).__name__)
