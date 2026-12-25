"""
Réponse ancrée pour une autre appli locale — `POST /api/rag/question` (plan RAG ouvert aux applis, étape 3, D4).
================================================================================================================
L'appli pose une question ; la GED fournit les extraits de SON périmètre (services/rag_extraits.py) ; l'IA
**locale** rédige une réponse courte qui cite ses sources, ou dit que les documents ne répondent pas.

Jamais GECO ici, quel que soit l'état du bouton « IA GECO » : on ne passe pas par `modeles_externes`, et un
modèle GECO réglé par erreur sur l'usage est refusé. L'usage `rag_applis` part dans `X-AI-Usage` ; le modèle
est celui du réglage `usage_models.rag_applis` (un nom, ou `usage:<intention>` que l'AIGUILLEUR traduit),
sinon le modèle par défaut — aucun nom de modèle n'est écrit ici.
"""
from __future__ import annotations

from logger import get_logger
from services.erreurs_metier import Conflit
from services.ollama_contexte import avec_usage

log = get_logger(__name__)

USAGE = "rag_applis"
CLE_PROMPT = "rag.applis.reponse"
NUM_PREDICT = 700          # une réponse courte, en français : au-delà le modèle paraphrase
AUCUNE_SOURCE = "Les documents retrouvés ne le disent pas : aucun document du périmètre ne répond à cette question."


def modele_du_rag() -> str:
    """Le modèle (ou l'alias d'intention) de l'usage, refusé s'il désigne GECO."""
    from services import runtime_config
    from services.ollama_service import est_geco

    modele = runtime_config.model_for(USAGE)
    if est_geco(modele):
        raise Conflit("L'usage « rag_applis » doit viser un modèle local : les questions des autres applis "
                      "ne partent jamais vers GECO (Paramètres › Services & modèles IA).")
    return modele


def _blocs(extraits: list[dict]) -> str:
    return "\n\n".join(f"--- Document {i} : {e.get('nom') or '?'} ---\n{e.get('extrait') or ''}"
                       for i, e in enumerate(extraits, start=1))


@avec_usage(USAGE)
async def repondre(question: str, extraits: list[dict]) -> dict:
    """
    {reponse, ancree, modele}. Sans extrait : réponse honnête toute faite, aucun appel à l'IA (`ancree` False).
    Avec extraits : génération locale, `modele` = le modèle qui a vraiment répondu (l'alias est traduit).
    """
    if not extraits:
        return {"reponse": AUCUNE_SOURCE, "ancree": False, "modele": None}
    from services import intentions, prompts
    from services.ollama_service import OllamaService

    modele = modele_du_rag()
    demande = prompts.rendre_cadre(
        CLE_PROMPT,
        question=prompts.encadrer_donnee(question, "question"),
        extraits=prompts.encadrer_donnee(_blocs(extraits), "extraits de documents"))
    intentions.oublier_reponse()
    texte = (await OllamaService().generate(demande, model=modele, num_predict=NUM_PREDICT) or "").strip()
    repondu = intentions.modele_repondu(modele)
    log.info("RAG applis — réponse générée", modele=repondu, nb_extraits=len(extraits), nb_chars=len(texte))
    return {"reponse": texte, "ancree": True, "modele": repondu}
