"""
Connecteur Mailjet — mailing (offre gratuite) — 25/11/2026
=========================================================
Mailjet envoie les mailings (lettres d'information, envois groupés) que les boîtes personnelles ne
doivent pas porter (limites d'envoi, réputation). Offre GRATUITE : environ 6 000 mails par mois et
200 par jour, à revérifier sur mailjet.com.

Ici : la connexion et son test (clés API, expéditeurs validés). L'envoi d'une campagne viendra avec
la rédaction (étape 16). C'est une SORTIE INTERNET : le test n'est lancé que sur confirmation.
"""
from __future__ import annotations

import httpx

from utils.erreurs import motif

API = "https://api.mailjet.com/v3/REST"
DELAI_S = 15.0


class ErreurMailjet(Exception):
    """Échec lisible, prêt à afficher."""


async def tester(cle: str, secret: str, transport: httpx.AsyncBaseTransport | None = None) -> dict:
    """Les expéditeurs du compte (adresse + état de validation). Lève `ErreurMailjet`."""
    if not cle or not secret:
        raise ErreurMailjet("Renseignez la clé API et la clé secrète Mailjet.")
    try:
        async with httpx.AsyncClient(auth=(cle, secret), timeout=DELAI_S, transport=transport) as c:
            r = await c.get(f"{API}/sender", params={"Limit": 50})
    except httpx.HTTPError as e:
        raise ErreurMailjet(f"Mailjet injoignable : {motif(e)}") from e
    if r.status_code == 401:
        raise ErreurMailjet("Clés Mailjet refusées (clé API ou clé secrète incorrecte).")
    if r.status_code != 200:
        raise ErreurMailjet(f"Mailjet a répondu HTTP {r.status_code}.")
    data = r.json().get("Data") or []
    return {"expediteurs": [{"adresse": s.get("Email"), "etat": s.get("Status")} for s in data]}
