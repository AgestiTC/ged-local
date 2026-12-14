"""
Service Ollama — erreurs et politique de nouvel essai (étape 14 bis : découpé de `ollama_service.py`)
====================================================================================================
Erreurs GECO (traduction des refus de l'AIGUILLEUR en messages français) et prédicats tenacity qui
décident si un appel se rejoue. Aucune dépendance vers `ollama_service`.
"""

import json
import unicodedata

import httpx

from logger import get_logger
from services.carte_occupee import CarteOccupee

log = get_logger(__name__)

# ─── Modèles GECO (IA externe, par l'AIGUILLEUR) — plan docs/plan-liste-modeles.md, étape 5a ───
# Un modèle GECO se nomme `geco/<id>`. Il se génère en dialecte OpenAI (route « chat/completions » sur
# `ollama_url`, qui est l'AIGUILLEUR ; voir `OllamaService._generate_geco`) : exception voulue à la règle « jamais /v1/* », qui vaut pour
# Ollama (`num_ctx` et `keep_alive` y seraient perdus) — côté GECO ces options n'existent pas.
#
# DÉFENSE EN PROFONDEUR (rien ne sort sans que TOUT cela soit vrai, vérifié À CHAQUE envoi) :
#   1. la route interactive (ou le worker pour un job interactif marqué) a ouvert `sortie_geco_autorisee`
#      — LISTE BLANCHE, défaut REFUS : un traitement de fond n'ouvre jamais ce contexte ;
#   2. le bouton « IA GECO » (`ia_destination`) est sur `geco` DANS LA BASE (lecture directe, jamais le
#      cache du processus) ; toute erreur de lecture = refus ;
#   3. la demande tient dans 32 Mio ;
#   4. une ligne de journal `sortie_geco` a pu être écrite AVANT l'envoi (sinon : pas d'envoi).
PREFIXE_GECO = "geco/"


def est_geco(modele: str | None) -> bool:
    """
    Le nom désigne-t-il un modèle GECO ? Préfixe RÉSERVÉ, comparé sur la forme normalisée (NFKC,
    casse repliée, espaces retirés) : `GECO/x`, ` geco/x` ou une variante Unicode sont GECO aussi.
    """
    return unicodedata.normalize("NFKC", modele or "").strip().casefold().startswith(PREFIXE_GECO)


# Codes stables des refus de l'AIGUILLEUR (corps JSON : `code` ou `error.code`).
CODE_PROJET_NON_AUTORISE = "projet_non_autorise"
CODE_SORTIE_NON_DEMANDEE = "sortie_non_demandee"
CODE_SURFACE_NON_PERMISE = "surface_non_permise"


class ErreurGeco(Exception):
    """
    Échec d'un envoi vers GECO, ou usage interdit d'un modèle `geco/…`. `str(exc)` est un message
    FRANÇAIS destiné à l'utilisateur ; `status_code` = code HTTP à lui rendre. Jamais de contenu
    (prompt, document) ni d'adresse dans le message.
    """

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def _code_refus(corps: bytes | None) -> str | None:
    """Code stable d'un refus de l'AIGUILLEUR (`code` ou `error.code`) — le reste du corps n'est JAMAIS lu ni relayé."""
    try:
        donnees = json.loads(corps or b"")
    except ValueError:
        return None
    if not isinstance(donnees, dict):
        return None
    erreur = donnees.get("error")
    code = donnees.get("code") or (erreur.get("code") if isinstance(erreur, dict) else None)
    return code.strip().lower() if isinstance(code, str) and len(code) <= 80 else None


def erreur_http_geco(statut: int, corps: bytes | None = None) -> ErreurGeco:
    """Traduit une réponse d'erreur de l'AIGUILLEUR en message compréhensible (jamais son corps)."""
    code = _code_refus(corps)
    if statut == 403 and code == CODE_SORTIE_NON_DEMANDEE:
        log.error("AIGUILLEUR : sortie GECO sans signal du bouton — défaut de Matothèque", code=code)
        return ErreurGeco("Défaut de Matothèque : l'envoi vers GECO est parti sans le signal du bouton « IA GECO ». "
                          "Rien n'est sorti. À signaler.", 500)
    if statut == 400 and code == CODE_SURFACE_NON_PERMISE:
        log.error("AIGUILLEUR : modèle GECO envoyé par un chemin non prévu — défaut de Matothèque", code=code)
        return ErreurGeco("Défaut de Matothèque : un modèle GECO a été envoyé par un chemin non prévu. "
                          "Rien n'est sorti. À signaler.", 500)
    if statut == 403:   # `projet_non_autorise`, ou code absent / inconnu : le message historique
        return ErreurGeco("Matothèque n'est pas autorisée à sortir vers GECO : l'autorisation s'ouvre "
                          "dans l'administration de l'AIGUILLEUR.", 403)
    if statut == 400:
        return ErreurGeco("L'AIGUILLEUR a refusé la requête GECO (HTTP 400) : modèle ou format non "
                          "accepté (texte seulement, modèle `geco/…`).", 400)
    if statut == 429:
        return ErreurGeco("GECO est saturé (HTTP 429) : trop de demandes. Réessayez dans un moment.", 429)
    if statut in (408, 504):
        return ErreurGeco(f"GECO n'a pas répondu à temps (HTTP {statut}). Réessayez plus tard.", 504)
    if statut >= 500:
        return ErreurGeco(f"GECO a répondu par une erreur (HTTP {statut}) : le modèle n'a pas pu "
                          "répondre. Réessayez plus tard.", 502)
    if 300 <= statut < 400:
        return ErreurGeco(f"L'AIGUILLEUR a répondu par une redirection (HTTP {statut}) : refusée, rien n'est suivi.", 502)
    return ErreurGeco(f"L'AIGUILLEUR a refusé la requête GECO (HTTP {statut}).", 502)


class EmbedLotNonSupporte(Exception):
    """Le serveur Ollama (ou le proxy) ne connaît pas `/api/embed` : repli sur `/api/embeddings`."""


def _attente_deja_longue(exc: BaseException) -> bool:
    """
    L'appel vient-il d'attendre jusqu'au bout de son délai (délai httpx dépassé, ou HTTP 504 : la
    passerelle coupe à 300 s) ? Le rejouer sur-le-champ redoublerait une attente de plusieurs minutes
    sur une carte déjà saturée — c'est exactement la tempête que le chantier combat. Le job est REPORTÉ
    par le worker (étape 5 du plan lots IA), avec un délai qui laisse la carte souffler.
    """
    if isinstance(exc, httpx.TimeoutException):
        return True
    return isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 504


def _rejouable(exc: BaseException, rejouer_apres_attente: bool = True) -> bool:
    """
    Un essai de plus dans l'appel ? Seule une `Exception` se rejoue : `asyncio.CancelledError` (annulation
    d'un job, arrêt du conteneur, `asyncio.wait_for` de la recherche) dérive de BaseException et tenacity
    la capture — sans cette garde l'annulation serait avalée et l'appel rejoué.
    Par défaut (rapports, comparatifs, assistant…) tout le reste se rejoue comme avant ; la chaîne IA
    passe `rejouer_apres_attente=False` pour ne pas redoubler une attente de 300 s (voir ci-dessus).
    """
    if not isinstance(exc, Exception):
        return False
    # Un refus ou un échec GECO ne se rejoue JAMAIS : rejouer, ce serait renvoyer le contenu sur
    # Internet une seconde fois (et journaliser deux envois pour une seule demande).
    if isinstance(exc, (ErreurGeco, CarteOccupee)):   # carte occupée : on vient d'attendre, l'écran doit le dire
        return False
    return rejouer_apres_attente or not _attente_deja_longue(exc)


def _rejouable_par_paquet(exc: BaseException, rejouer_apres_attente: bool = True) -> bool:
    """`embed_many` : jamais pour une route inconnue (`EmbedLotNonSupporte`) ni après un délai httpx
    dépassé (contrat de l'étape 2) ; un 504 ne se rejoue que si `rejouer_apres_attente`."""
    if not isinstance(exc, Exception) or isinstance(exc, (EmbedLotNonSupporte, httpx.TimeoutException)):
        return False
    return _rejouable(exc, rejouer_apres_attente)


def _decision(predicat):
    """Adapte un prédicat `(exception, rejouer_apres_attente)` à tenacity : le paramètre est lu dans les
    arguments de l'appel (`rejouer_apres_attente=...`), « vrai » par défaut."""
    def decide(retry_state) -> bool:
        sortie = retry_state.outcome
        if sortie is None or not sortie.failed:
            return False
        return predicat(sortie.exception(), retry_state.kwargs.get("rejouer_apres_attente", True))
    return decide
