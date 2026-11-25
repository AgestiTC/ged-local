"""
Texte d'une exception, pour un message montré à l'utilisateur.

`f"Ollama injoignable : {exc}"` affichait « Ollama injoignable : » suivi de RIEN dès que l'exception
n'a pas de texte — c'est le cas de la plupart des délais httpx (`ConnectTimeout`, `ReadTimeout`…).
Constaté le 25/11/2026 sur le diagnostic IA (Paramètres › Demandes Mise à jour internet).
"""

# Exceptions httpx courantes sans message : un libellé français plutôt qu'un nom de classe.
_LIBELLES = {
    "ConnectTimeout": "délai de connexion dépassé",
    "ReadTimeout": "délai de réponse dépassé",
    "WriteTimeout": "délai d'envoi dépassé",
    "PoolTimeout": "trop de connexions en attente",
    "TimeoutException": "délai dépassé",
    "ConnectError": "connexion impossible",
    "RemoteProtocolError": "connexion coupée par le serveur",
}


def motif(exc: BaseException) -> str:
    """Le texte de l'exception, ou à défaut un libellé lisible — jamais une chaîne vide."""
    texte = str(exc).strip()
    if texte:
        return texte
    nom = type(exc).__name__
    return _LIBELLES.get(nom, nom)
