"""
Doublons de contacts — repérés, JAMAIS fusionnés seuls — plan mails/agenda, D4 (25/11/2026)
==========================================================================================
Deux fiches sont « la même personne probable » si elles partagent un e-mail ou un numéro de
téléphone (comparé chiffres seuls, +33 ramené à 0). Les fiches liées en chaîne forment un groupe.
L'écran PROPOSE la fusion ; c'est l'utilisateur qui la décide (`fusionner_champs`). Fonctions PURES.
"""
from __future__ import annotations

from services.dav.vcard import normaliser_telephone

TELEPHONE_MIN = 9     # « 112 », « 3631 » : des numéros courts partagés ne désignent pas une personne


def cles(contact: dict) -> set[str]:
    cles_ = {f"m:{e.strip().lower()}" for e in contact.get("emails") or [] if e and e.strip()}
    for t in contact.get("telephones") or []:
        n = normaliser_telephone(t)
        if len(n) >= TELEPHONE_MIN:
            cles_.add(f"t:{n}")
    return cles_


def groupes(contacts: list[dict]) -> list[dict]:
    """[{ids: [...], raisons: ["même e-mail x", ...]}] — groupes de 2 fiches ou plus."""
    parent = {c["id"]: c["id"] for c in contacts}

    def racine(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    premier: dict[str, str] = {}
    raisons: dict[str, set[str]] = {}
    for c in contacts:
        for k in sorted(cles(c)):
            if k in premier:
                a, b = racine(premier[k]), racine(c["id"])
                if a != b:
                    parent[b] = a
                quoi = f"même e-mail {k[2:]}" if k.startswith("m:") else f"même téléphone {k[2:]}"
                raisons.setdefault(premier[k], set()).add(quoi)
            else:
                premier[k] = c["id"]
    par_racine: dict[str, list[str]] = {}
    for c in contacts:
        par_racine.setdefault(racine(c["id"]), []).append(c["id"])
    resultat = []
    for ids in par_racine.values():
        if len(ids) > 1:
            motifs = sorted({r for i in ids for r in raisons.get(i, set())})
            resultat.append({"ids": ids, "raisons": motifs})
    return resultat


def _union(a: list | None, b: list | None, cle=lambda x: x) -> list:
    vus, sortie = set(), []
    for x in [*(a or []), *(b or [])]:
        k = cle(x)
        if x and k not in vus:
            vus.add(k)
            sortie.append(x)
    return sortie


def fusionner_champs(garder: dict, retirer: dict) -> dict:
    """Les champs de la fiche gardée, complétés par l'autre (rien n'est perdu, rien n'est écrasé)."""
    notes = dict.fromkeys([(garder.get("note") or "").strip(), (retirer.get("note") or "").strip()])
    return {
        "nom_affiche": garder.get("nom_affiche") or retirer.get("nom_affiche"),
        "prenom": garder.get("prenom") or retirer.get("prenom"),
        "nom": garder.get("nom") or retirer.get("nom"),
        "organisation": garder.get("organisation") or retirer.get("organisation"),
        "emails": _union(garder.get("emails"), retirer.get("emails"), lambda e: e.strip().lower()),
        "telephones": _union(garder.get("telephones"), retirer.get("telephones"), normaliser_telephone),
        "adresses": _union(garder.get("adresses"), retirer.get("adresses"), lambda a: a.strip().lower()),
        "anniversaire": garder.get("anniversaire") or retirer.get("anniversaire"),
        "note": "\n\n".join(n for n in notes if n),
    }
