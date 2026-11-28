"""
Rangement — supprimer = mettre à la corbeille du NAS (option A, choisie par Thomas le 28/11/2026).

Matothèque n'efface jamais un fichier : « Supprimer » range l'élément dans la corbeille Synology du
partage (`#recycle/<son dossier d'origine>`, la forme que DSM emploie lui-même), par le même lot que
tout rangement — aperçu, journal `reorg_moves`, annulation. DSM purge ensuite la corbeille selon ses
propres réglages. La corbeille est à la RACINE du partage : un emplacement déclaré sur un sous-dossier
ne peut pas y ranger (elle serait hors de l'emplacement), et une corbeille désactivée (pas de dossier
`#recycle`) bloque la suppression au moment de ranger, plutôt que d'en créer une fausse.
"""

from __future__ import annotations

import posixpath

from services.rangement.depot import Emplacement

#: Destination réservée d'une proposition « à supprimer » ; dossier de la corbeille DSM du partage.
CORBEILLE = "#recycle"

CORBEILLE_ABSENTE = ("corbeille du partage absente : activer la corbeille dans DSM "
                     "(Panneau de configuration › Dossier partagé › Modifier › Activer la corbeille)")


def corbeille_refusee(emp: Emplacement | None) -> str | None:
    """Pourquoi cet emplacement ne peut pas mettre à la corbeille ; None s'il le peut."""
    if emp is None:
        return "Emplacement inconnu."
    if emp.est_smb:
        if (emp.sous_dossier or "/").strip("/"):
            return ("La corbeille du NAS est à la racine du partage, hors de cet emplacement "
                    f"(dossier « {emp.sous_dossier} ») : déclarer le partage entier pour pouvoir supprimer.")
        return None
    if not emp.sur_serveur:
        return "Seul un emplacement du NAS peut mettre à la corbeille."
    return None


def dossier_corbeille(chemin: str) -> str:
    """Où l'élément atterrit : `#recycle/<son dossier d'origine>` (« DVD/Zootopie.mkv » → « #recycle/DVD »)."""
    parent = posixpath.dirname(chemin.strip("/"))
    return f"{CORBEILLE}/{parent}" if parent else CORBEILLE


def est_suppression(destination: str | None) -> bool:
    return destination is not None and destination.strip("/") == CORBEILLE
