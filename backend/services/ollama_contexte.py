"""
Service Ollama — contexte déclaré à la passerelle (étape 14 bis : découpé de `ollama_service.py`)
==============================================================================================
Priorité (interactif / batch) et usage (enrichissement, vision, rapport…) des appels IA du contexte
courant, et les en-têtes `X-AI-*` qui les portent. Aucune dépendance vers `ollama_service`.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token

from config import get_settings

# Priorité déclarée à la passerelle (plan docs/plan-file-ia-priorites.md, étape 4, 02/11/2026) :
# « interactif » pour ce qu'un utilisateur attend à l'écran, « batch » pour le reste. AIGUILLEUR la
# JOURNALISE aujourd'hui sans l'appliquer (app/logs.py) ; elle servira à son ordonnancement GPU.
# Posée par le worker (selon le type de tâche) et par le middleware HTTP (une requête = interactif).
# Hors de ces contextes : « batch ». Aucun ordonnancement ici — c'est le rôle de la passerelle.
_PRIORITE_IA: ContextVar[str] = ContextVar("priorite_ia", default="batch")


def priorite_ia(valeur: str) -> Token:
    """Fixe la priorité des appels IA du contexte courant ; rend le jeton pour `_PRIORITE_IA.reset`."""
    return _PRIORITE_IA.set("interactif" if valeur == "interactif" else "batch")


# Usage déclaré à la passerelle (plan docs/plan-lots-ia-par-modele.md, étape 1) : QUELLE étape fait
# l'appel. Mêmes noms que `runtime_config.usage_model` (« embeddings », « vision », « enrichissement »,
# « rapport », « chat »…). Jamais vide : « autre » quand rien n'est posé. On DÉCLARE seulement ;
# routage et repli restent à la passerelle.
_USAGE_DEFAUT = "autre"


_USAGE_IA: ContextVar[str] = ContextVar("usage_ia", default=_USAGE_DEFAUT)


@contextmanager
def usage_ia(valeur: str) -> Iterator[None]:
    """
    Déclare l'usage des appels IA du bloc `with`, puis RESTAURE la valeur précédente (même sur
    exception) : l'usage ne déborde ni sur l'appel suivant, ni sur une autre tâche asyncio
    (chaque tâche a sa copie du contexte). Une valeur vide retombe sur « autre ».
    """
    jeton = _USAGE_IA.set((valeur or "").strip() or _USAGE_DEFAUT)
    try:
        yield
    finally:
        _USAGE_IA.reset(jeton)


def avec_usage(valeur: str):
    """
    Décorateur d'une fonction `async` qui envoie un prompt : ses appels IA portent l'usage `valeur`
    (prompts A3b, 18/11/2026 — 25 fonctions partaient en « autre »). Même effet que `with usage_ia(…)`
    autour du corps. ATTENTION : « enrichissement », « embeddings », « vision » sont des usages DE FOND,
    refusés à GECO — jamais sur une fonction servie à une demande interactive.
    """
    import functools

    def deco(fn):
        @functools.wraps(fn)
        async def enveloppe(*args, **kwargs):
            with usage_ia(valeur):
                return await fn(*args, **kwargs)
        enveloppe.usage_ia = valeur   # lu par les tests (tests/test_usage_declare.py)
        return enveloppe
    return deco


def entetes_projet() -> dict[str, str]:
    """
    Nomme nos appels dans le journal de la passerelle AIGUILLEUR, qui ne sait pas autrement
    distinguer ses clients. Sans effet quand on parle à Ollama en direct : un en-tête inconnu
    est ignoré. L'identité est DÉCLARÉE, pas prouvée — la passerelle le sait et journalise
    aussi l'adresse source.

    `AI_PROJECT` (env) : une pile de TEST se nomme autrement (ex. « ged-local-verif »), sinon
    son trafic se confond avec celui de la prod dans le journal de la passerelle — Docker
    réécrit l'adresse source, l'en-tête est le SEUL discriminant.

    À joindre à TOUT appel vers `ollama_url`, sondes comprises : la sonde de l'écran d'état
    partait sans, 518 appels anonymes par nuit (relevé AIGUILLEUR du 29/09/2026).
    """
    return {"X-AI-Project": get_settings().ai_project or "ged-local",
            "X-AI-Priority": _PRIORITE_IA.get(),
            "X-AI-Usage": _USAGE_IA.get() or _USAGE_DEFAUT}
