"""
Registre des Tiers — plan « Factures des tiers », étape 1
=========================================================
Validation des champs et préremplissage des six tiers cités par Thomas (EDF, Foncia, Free, CDC,
Veolia, Amazon), DÉSACTIVÉS : il les complète (expéditeurs, dossier, propriétaire) avant qu'ils servent.
Aucun appel réseau ici.

Les expéditeurs ne sont PAS préremplis : une adresse d'envoi devinée rattacherait de faux mails à la
voie mail (étape 2). Thomas les saisit d'après ses vrais mails.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.tiers import CATEGORIES, PERIODICITES, VOIES, Tiers

log = get_logger(__name__)

#: (nom, catégorie, voies, périodicité) — « CDC » reste en « autre » tant que D7 n'est pas tranchée.
PREREMPLIS: tuple[tuple[str, str, tuple[str, ...], str | None], ...] = (
    ("EDF", "energie", ("mail",), None),
    ("Foncia", "logement", ("mail", "depot"), None),
    ("Free", "telecom", ("mail",), "mensuelle"),
    ("CDC", "autre", ("depot",), None),
    ("Veolia", "eau", ("mail",), None),
    ("Amazon", "achats", ("mail",), "a_l_achat"),
)

_DOMAINE = re.compile(r"^(?=.{3,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_ADRESSE = re.compile(r"^[a-z0-9._%+'-]{1,64}@(.+)$")


def normaliser_expediteur(valeur: str) -> str:
    """Une adresse (`factures@edf.fr`) ou un domaine (`edf.fr`, `@edf.fr`), en minuscules. ValueError sinon."""
    v = (valeur or "").strip().lower()
    if v.startswith("@"):
        v = v[1:]
    m = _ADRESSE.match(v)
    domaine = m.group(1) if m else v
    if not _DOMAINE.match(domaine):
        raise ValueError(f"« {valeur} » n'est ni une adresse mail ni un domaine (ex. edf.fr)")
    return v


def normaliser_expediteurs(valeurs: list[str]) -> list[str]:
    """Normalise, retire les vides et les doublons, garde l'ordre de saisie."""
    propres: list[str] = []
    for brut in valeurs:
        if not str(brut).strip():
            continue
        v = normaliser_expediteur(str(brut))
        if v not in propres:
            propres.append(v)
    return propres


def normaliser_voies(valeurs: list[str]) -> list[str]:
    inconnues = [v for v in valeurs if v not in VOIES]
    if inconnues:
        raise ValueError(f"voie inconnue : {', '.join(inconnues)} (attendu : {' | '.join(VOIES)})")
    return [v for v in VOIES if v in valeurs]      # ordre de préférence (D1), sans doublon


def verifier_categorie(valeur: str) -> str:
    if valeur not in CATEGORIES:
        raise ValueError(f"catégorie attendue : {' | '.join(CATEGORIES)}")
    return valeur


def verifier_periodicite(valeur: str | None) -> str | None:
    if valeur in (None, ""):
        return None
    if valeur not in PERIODICITES:
        raise ValueError(f"périodicité attendue : {' | '.join(PERIODICITES)}")
    return valeur


async def preremplir(db: AsyncSession) -> int:
    """Ajoute les tiers cités qui manquent (par nom, sans tenir compte de la casse). Rend le nombre ajouté."""
    existants = {n.lower() for n in (await db.execute(select(Tiers.nom))).scalars().all()}
    ajoutes = 0
    for nom, categorie, voies, periodicite in PREREMPLIS:
        if nom.lower() in existants:
            continue
        db.add(Tiers(nom=nom, categorie=categorie, voies=list(voies), expediteurs=[],
                     periodicite=periodicite, actif=False))
        ajoutes += 1
    if ajoutes:
        await db.commit()
        log.info("Tiers préremplis", ajoutes=ajoutes)
    return ajoutes
