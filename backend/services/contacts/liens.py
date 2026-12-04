"""
Liens d'un contact — plan mails/agenda, fin de D4 (04/12/2026)
==============================================================
Une fiche contact est reliée, SANS table de liaison, à ce qui porte le même e-mail ou le même
téléphone : les intervenants du module Nounou (et par eux, leur dossier), et les mails reçus.
Calculer plutôt que stocker : un lien stocké se périme dès qu'on corrige un numéro d'un côté ou de
l'autre ; une correspondance recalculée ne ment jamais. Fonctions PURES (testées sans base).
"""
from __future__ import annotations

from services.dav.vcard import normaliser_telephone

# En dessous, un « numéro » n'identifie personne (« 15 », « 3949 » …) : pas de correspondance.
CHIFFRES_MIN = 8


def cle_email(e: str | None) -> str:
    e = (e or "").strip().lower()
    return e if "@" in e else ""


def cle_telephone(t: str | None) -> str:
    n = normaliser_telephone(t or "")
    return n if len(n) >= CHIFFRES_MIN else ""


def cles(emails: list | None, telephones: list | None) -> tuple[set[str], set[str]]:
    """Les e-mails et numéros comparables d'une fiche (vides et trop courts écartés)."""
    return ({k for k in map(cle_email, emails or []) if k},
            {k for k in map(cle_telephone, telephones or []) if k})


def raisons(contact: tuple[set[str], set[str]], email: str | None, telephone: str | None) -> list[str]:
    """Pourquoi une personne (un e-mail, un téléphone) correspond à une fiche : [] si elle n'y correspond pas."""
    emails, tels = contact
    r = []
    if (k := cle_email(email)) and k in emails:
        r.append("e-mail")
    if (k := cle_telephone(telephone)) and k in tels:
        r.append("téléphone")
    return r
