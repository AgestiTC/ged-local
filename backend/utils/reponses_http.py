"""Réponses HTTP communes (plan cohérence-structure, étape 11, lot D) : sortie de `routers/export.py`."""
from urllib.parse import quote

from fastapi.responses import Response


def fichier_reponse(data: bytes, nom_fichier: str, media_type: str) -> Response:
    """
    Renvoie des octets en pièce jointe téléchargeable, SANS écrire sur disque.
    Évite toute dépendance aux droits du montage `storage/exports` (le conteneur tourne en
    uid 10001 ; un montage root donnait « Permission denied » au `doc.save()`). `filename*`
    encode l'UTF-8 pour les accents.
    """
    dispo = f"attachment; filename*=UTF-8''{quote(nom_fichier)}"
    return Response(content=data, media_type=media_type, headers={"Content-Disposition": dispo})
