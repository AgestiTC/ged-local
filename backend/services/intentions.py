"""
Intentions : laisser la passerelle AIGUILLEUR choisir le modèle d'un usage.

Un usage réglé sur `usage:<intention>` (Paramètres › Services & modèles IA) n'envoie plus de NOM de
modèle : il envoie l'intention, et c'est l'AIGUILLEUR qui la traduit en modèle, d'après sa propre table
`usage → modèle` (la seule tenue à jour pour toutes les applications qui partagent la carte de PC-GAME).
Demande de Thomas du 23/12/2026 : « pas de modèle en dur, c'est l'AIGUILLEUR qui donne le meilleur ».

Pourquoi l'alias dans le champ `model` plutôt qu'un corps sans modèle : les ~40 appels de Matothèque
passent tous un `model` ; l'alias traverse ce chemin sans le changer, et la passerelle ne remplace que lui
(contrat AIGUILLEUR 0.9.0 : un vrai nom n'est jamais touché, une intention inconnue est refusée en 404).

Ce module ne dépend que de `runtime_config` : il est importé par le client Ollama comme par les routes.
"""

from contextvars import ContextVar
from urllib.parse import urlsplit

import httpx

from logger import get_logger
from services import runtime_config

log = get_logger(__name__)

PREFIXE = "usage:"

# Usages qui ne se confient JAMAIS à la passerelle, quoi qu'elle publie :
#   - embeddings : changer de modèle rend les vecteurs déjà stockés incomparables à ceux de la recherche ;
#   - vision et lectures manuscrites : leurs candidats sont choisis parmi les modèles installés capables
#     de lire une image.
USAGES_NOMMES = frozenset({"embeddings", "vision", "transcription_manuscrit", "relecture_manuscrit"})

# Vrai modèle qui a répondu au dernier appel de CETTE tâche asyncio (la passerelle remplace l'alias, et
# Ollama rend le nom réel dans sa réponse). Sert à écrire « ministral-3:14b », pas « usage:… », sur une fiche.
_REPONDU: ContextVar[str | None] = ContextVar("modele_repondu", default=None)


def nom(modele: object) -> str:
    """L'intention portée par un alias (`usage:Rapport` → `rapport`), vide si ce n'en est pas un."""
    brut = modele.strip() if isinstance(modele, str) else ""
    return brut[len(PREFIXE):].strip().lower() if brut.lower().startswith(PREFIXE) else ""


def est_intention(modele: object) -> bool:
    """Le nom donné est-il un alias `usage:<intention>` (et non un vrai nom de modèle) ?"""
    return bool(nom(modele))


def alias(intention: str) -> str:
    return PREFIXE + (intention or "").strip().lower()


def _origine(url: str) -> tuple[str, int | None]:
    morceaux = urlsplit((url or "").strip())
    return (morceaux.hostname or "").lower(), morceaux.port


def vers_passerelle(base_url: str | None = None) -> bool:
    """
    L'adresse appelée (défaut : `ollama_url`) est-elle l'AIGUILLEUR ? Vrai seulement si `aiguilleur_url`
    est réglée ET désigne le même hôte et le même port. Un retour arrière vers l'Ollama direct de PC-GAME
    (procédure E4) rend donc Faux sans rien d'autre à changer : Ollama ne connaît aucune intention.
    """
    passerelle = runtime_config.effective("aiguilleur_url")
    if not (passerelle or "").strip():
        return False
    hote, port = _origine(passerelle)
    return bool(hote) and (hote, port) == _origine(base_url or runtime_config.effective("ollama_url"))


def modele_envoye(modele: str, base_url: str | None = None) -> str:
    """
    Ce qui part dans le champ `model`. Une intention n'est envoyée telle quelle qu'à la passerelle ;
    vers un Ollama direct elle serait un « modèle introuvable », on retombe alors sur le modèle par défaut
    et on le dit dans le journal (jamais en silence : c'est un réglage devenu sans effet).
    """
    if not est_intention(modele) or vers_passerelle(base_url):
        return modele
    repli = runtime_config.effective("default_model")
    log.warning("Intention sans passerelle : modèle par défaut utilisé", intention=nom(modele), modele=repli,
                action="Régler « aiguilleur_url » sur l'adresse appelée, ou choisir un modèle pour cet usage")
    return repli


def oublier_reponse() -> None:
    _REPONDU.set(None)


def noter_reponse(modele: object) -> None:
    """Retient le modèle rendu par Ollama dans sa réponse (champ `model`)."""
    _REPONDU.set(modele.strip() if isinstance(modele, str) and modele.strip() else None)


def modele_repondu(demande: str) -> str:
    """
    Nom à écrire après un appel : le vrai modèle si une intention avait été demandée et que la réponse
    le donne, sinon le nom demandé (un vrai nom reste celui qu'on a demandé, comme avant).
    """
    return (_REPONDU.get() or demande) if est_intention(demande) else demande


async def publiees() -> list[str] | None:
    """
    Intentions que l'AIGUILLEUR sait router (`usages` de son `/status`, sans authentification), en
    minuscules. None si la passerelle n'est pas réglée ou ne répond pas : « inconnu », pas « aucune ».
    """
    url = (runtime_config.effective("aiguilleur_url") or "").strip()
    if not url:
        return None
    try:
        from services.ollama_contexte import entetes_projet
        async with httpx.AsyncClient(timeout=httpx.Timeout(2.0), headers=entetes_projet()) as client:
            reponse = await client.get(url.rstrip("/") + "/status")
        corps = reponse.json() if reponse.status_code == 200 else None
    except Exception:  # noqa: BLE001 — réseau ou JSON invalide : même verdict, « inconnu »
        return None
    usages = corps.get("usages") if isinstance(corps, dict) else None
    if not isinstance(usages, list):
        return None
    return sorted({u.strip().lower() for u in usages if isinstance(u, str) and u.strip()})


def refus_reglage(usage: str, modele: str, connues: list[str] | None) -> str | None:
    """
    Pourquoi `usage_models[usage] = modele` (une intention) ne peut pas être enregistré, ou None si
    c'est permis. `connues` = `publiees()` ; None (passerelle muette) ne refuse pas : on ne bloque pas
    un réglage sur une panne passagère, l'appel dira lui-même si l'intention est inconnue.
    """
    if usage in USAGES_NOMMES:
        return (f"usage_models : l'usage « {usage} » exige un modèle nommé, il ne peut pas être confié à "
                "l'AIGUILLEUR")
    if not vers_passerelle():
        return (f"usage_models : « {modele} » confie le choix du modèle à l'AIGUILLEUR, or l'adresse de "
                "l'IA n'est pas celle de la passerelle (réglez d'abord « aiguilleur_url »)")
    if connues is not None and nom(modele) not in connues:
        return (f"usage_models : l'AIGUILLEUR ne connaît pas l'intention « {nom(modele)} » "
                f"(il publie : {', '.join(connues) or 'aucune'})")
    return None
