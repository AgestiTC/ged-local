"""
Abonnements — lettres d'info et notifications reconnues SANS IA (plan mails-tri-pj, M3, 26/11/2026)
==================================================================================================
Les en-têtes relevés depuis M1 (`mail_messages.entetes_tri`) disent eux-mêmes ce qu'est un mail
envoyé en masse :

- **Lettre d'info** (`lettres_info`) : `List-Unsubscribe`, `List-Id` ou `Precedence: bulk|list` —
  l'expéditeur déclare un envoi à une liste, avec (souvent) un moyen de se désinscrire ;
- **Information** (`information`) : `Auto-Submitted` (message produit par une machine : avis
  d'expédition, alerte, accusé) ou une adresse « ne-pas-répondre », sans en-tête de liste.

Ces catégories sont celles de la liste fermée D-10 ; elles sont posées par RÈGLE (`categorie_par =
"regle"`), jamais par-dessus un choix de l'utilisateur. Le lien de désinscription est LU ici, jamais
suivi : la désinscription est un geste confirmé (T-2), fait par la route qui vérifie la destination.
Tout est PUR (testé sans serveur).
"""
from __future__ import annotations

import re

LETTRES_INFO = "lettres_info"
INFORMATION = "information"

_CHEVRONS = re.compile(r"<\s*([^<>]+?)\s*>")
_PAS_DE_REPONSE = re.compile(
    r"^(no[-_.]?reply|noreply|do[-_.]?not[-_.]?reply|ne[-_.]?pas[-_.]?repondre|nepasrepondre|"
    r"notifications?|notify|alertes?|alerts?|mailer[-_.]?daemon)([-_.+][^@]*)?@", re.I)


def lire_desabonnement(entetes: dict | None) -> dict | None:
    """
    `List-Unsubscribe` (+ `List-Unsubscribe-Post`) → {url, mailto, un_clic} ; None s'il n'y a ni lien
    https/http ni mailto. `un_clic` = désinscription RFC 8058 possible (POST sur l'URL https, sans page).
    """
    brut = (entetes or {}).get("list-unsubscribe") or ""
    url = mailto = None
    for cible in _CHEVRONS.findall(brut):
        c = cible.strip()
        if c.lower().startswith(("https://", "http://")) and url is None:
            url = c
        elif c.lower().startswith("mailto:") and mailto is None:
            mailto = c
    if not url and not mailto:
        return None
    post = ((entetes or {}).get("list-unsubscribe-post") or "").replace(" ", "").lower()
    un_clic = bool(url and url.lower().startswith("https://") and "list-unsubscribe=one-click" in post)
    return {"url": url, "mailto": mailto, "un_clic": un_clic}


def classer(entetes: dict | None, expediteur: str | None) -> tuple[str, str] | None:
    """(catégorie, raison lisible) d'un mail envoyé en masse, ou None (rien ne le dit : l'IA verra, M4)."""
    e = entetes or {}
    if e.get("list-unsubscribe"):
        return LETTRES_INFO, "lien de désinscription (List-Unsubscribe)"
    if e.get("list-id"):
        return LETTRES_INFO, f"liste d'envoi ({e['list-id'][:80]})"
    precedence = (e.get("precedence") or "").strip().lower()
    if precedence in ("bulk", "list"):
        return LETTRES_INFO, f"envoi en masse (Precedence: {precedence})"
    auto = (e.get("auto-submitted") or "").strip().lower()
    if auto and auto != "no":
        return INFORMATION, f"message automatique (Auto-Submitted: {auto[:40]})"
    if expediteur and _PAS_DE_REPONSE.match(expediteur.strip()):
        return INFORMATION, "adresse « ne pas répondre »"
    return None


def poser(message, entetes: dict | None) -> bool:
    """Classe un mail relevé (catégorie, raison, désabonnement), SAUF s'il a déjà une catégorie : un choix
    de l'utilisateur ou de l'IA n'est jamais écrasé par une règle. Rend vrai si quelque chose a été posé."""
    if getattr(message, "categorie", None):
        return False
    trouve = classer(entetes, getattr(message, "expediteur", None))
    if trouve is None:
        return False
    message.categorie, message.tri_raison = trouve
    message.categorie_par = "regle"
    message.abonnement = lire_desabonnement(entetes) if trouve[0] == LETTRES_INFO else None
    return True
