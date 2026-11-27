"""
Tâches iCalendar (VTODO, RFC 5545) — lecture et écriture — plan mails/agenda, D6 (27/11/2026)
============================================================================================
Une liste de tâches est un agenda CalDAV qui porte des VTODO (Synology Calendar : « listes de
tâches » ; Home Assistant les voit en entités `todo` par son intégration CalDAV ; Android par
DAVx⁵ + une appli de tâches). Matothèque lit les champs utiles (titre, note, échéance, priorité,
état) et, à l'écriture, ne REMPLACE que les champs qu'on lui demande de changer : alarmes,
catégories, sous-tâches posées ailleurs sont recopiées telles quelles. Fonctions PURES.

Échéance : un instant est rendu en UTC ; une échéance « jour » (DUE;VALUE=DATE) garde sa date
(`echeance_journee=True`, 00:00 UTC du jour) — comme les journées entières de l'agenda.
Priorité iCalendar : 0 = aucune, 1 = la plus haute … 9 = la plus basse.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from services.agenda.ical import (ErreurIcal, _decouper, _deplier, _echapper, _plier, _texte, lire_date)

FAIT, A_FAIRE, EN_COURS, ANNULE = "COMPLETED", "NEEDS-ACTION", "IN-PROCESS", "CANCELLED"
_ETATS = {FAIT, A_FAIRE, EN_COURS, ANNULE}


def lire_vtodos(texte: str) -> list[dict]:
    """Les VTODO d'un calendrier : {prop: [(params, valeur)…]} (sous-composants VALARM ignorés)."""
    if "BEGIN:VCALENDAR" not in texte.upper() and "BEGIN:VTODO" not in texte.upper():
        raise ErreurIcal("Ce n'est pas un contenu iCalendar.")
    taches, courant, profondeur = [], None, 0
    for ligne in _deplier(texte):
        nom, params, valeur = _decouper(ligne)
        if nom == "BEGIN":
            if valeur.upper() == "VTODO" and courant is None:
                courant, profondeur = {}, 0
            elif courant is not None:
                profondeur += 1
            continue
        if nom == "END":
            if courant is not None:
                if valeur.upper() == "VTODO" and profondeur == 0:
                    taches.append(courant)
                    courant = None
                else:
                    profondeur -= 1
            continue
        if courant is not None and profondeur == 0:
            courant.setdefault(nom, []).append((params, valeur))
    return taches


def _valeur(t: dict, nom: str) -> str:
    v = (t.get(nom) or [None])[0]
    return v[1] if v else ""


def _instant(d: date | datetime) -> datetime:
    if isinstance(d, datetime):
        return d.astimezone(timezone.utc)
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


def lire_taches(texte: str) -> list[dict]:
    """
    Les tâches d'une ressource : [{uid, titre, description, echeance, echeance_journee, priorite, statut,
    fait, termine_le, recurrent}]. Une tâche répétée n'est rendue qu'une fois (sa définition) ; ses
    exceptions (RECURRENCE-ID) sont ignorées. Une date illisible n'efface pas la tâche : sans échéance.
    """
    brutes = lire_vtodos(texte)
    maitres = [t for t in brutes if "RECURRENCE-ID" not in t] or brutes[:1]
    sortie = []
    for t in maitres:
        echeance, journee = None, False
        brut = (t.get("DUE") or [None])[0]
        if brut:
            try:
                d = lire_date(brut[1], brut[0])
                echeance, journee = _instant(d), not isinstance(d, datetime)
            except ErreurIcal:
                pass
        termine = None
        brut = (t.get("COMPLETED") or [None])[0]
        if brut:
            try:
                termine = _instant(lire_date(brut[1], brut[0]))
            except ErreurIcal:
                pass
        statut = (_valeur(t, "STATUS") or A_FAIRE).strip().upper()
        statut = statut if statut in _ETATS else A_FAIRE
        if termine and statut not in (FAIT, ANNULE):
            statut = FAIT         # certains clients posent COMPLETED sans STATUS
        try:
            priorite = max(0, min(9, int(_valeur(t, "PRIORITY") or 0)))
        except ValueError:
            priorite = 0
        sortie.append({
            "uid": _valeur(t, "UID").strip() or None,
            "titre": _texte(_valeur(t, "SUMMARY")) or "(sans titre)",
            "description": _texte(_valeur(t, "DESCRIPTION")) or None,
            "echeance": echeance, "echeance_journee": journee, "priorite": priorite,
            "statut": statut, "fait": statut == FAIT, "termine_le": termine,
            "recurrent": "RRULE" in t or "RDATE" in t,
        })
    return sortie


def _ligne_due(echeance: date | datetime) -> str:
    if isinstance(echeance, datetime):
        return "DUE:" + echeance.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return "DUE;VALUE=DATE:" + echeance.strftime("%Y%m%d")


def _horodatage(maintenant: datetime | None) -> str:
    return (maintenant or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def creer_tache(*, titre: str, echeance: date | datetime | None = None, priorite: int = 0,
                description: str | None = None, uid: str | None = None,
                maintenant: datetime | None = None) -> tuple[str, str]:
    """(VCALENDAR d'une seule VTODO « à faire », uid)."""
    uid = uid or f"{uuid.uuid4()}@matotheque"
    h = _horodatage(maintenant)
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Matotheque//Taches//FR", "BEGIN:VTODO", f"UID:{uid}",
              f"DTSTAMP:{h}", f"CREATED:{h}", f"LAST-MODIFIED:{h}", f"SUMMARY:{_echapper(titre)}",
              f"STATUS:{A_FAIRE}"]
    if echeance is not None:
        lignes.append(_ligne_due(echeance))
    if priorite:
        lignes.append(f"PRIORITY:{max(0, min(9, int(priorite)))}")
    if description:
        lignes.append(f"DESCRIPTION:{_echapper(description)}")
    lignes += ["END:VTODO", "END:VCALENDAR"]
    return "\r\n".join(_plier(x) for x in lignes) + "\r\n", uid


def modifier_tache(texte: str, champs: dict, maintenant: datetime | None = None) -> str:
    """
    La ressource `texte` (UNE tâche, non répétée) avec SEULEMENT les champs présents dans `champs`
    réécrits : `titre`, `description` (None = retirée), `echeance` (date | datetime | None = retirée),
    `priorite` (0 = aucune), `fait` (bool). Tout le reste de la VTODO est recopié. SEQUENCE incrémentée.
    Lève ErreurIcal si la ressource n'est pas modifiable ici.
    """
    vtodos = lire_vtodos(texte)
    if len(vtodos) != 1:
        raise ErreurIcal("Cette ressource contient plusieurs tâches : modifiez-la depuis votre appli de tâches.")
    t = vtodos[0]
    if any(k in t for k in ("RRULE", "RDATE", "RECURRENCE-ID")):
        raise ErreurIcal("Tâche répétée : modifiez-la depuis votre appli de tâches (téléphone ou Synology).")
    try:
        sequence = int(_valeur(t, "SEQUENCE") or 0) + 1
    except ValueError:
        sequence = 1
    h = _horodatage(maintenant)
    remplaces = {"DTSTAMP", "LAST-MODIFIED", "SEQUENCE"}
    nouveaux = [f"DTSTAMP:{h}", f"LAST-MODIFIED:{h}", f"SEQUENCE:{sequence}"]
    if "titre" in champs:
        remplaces.add("SUMMARY")
        nouveaux.append(f"SUMMARY:{_echapper(champs['titre'])}")
    if "description" in champs:
        remplaces |= {"DESCRIPTION", "X-ALT-DESC"}
        if champs["description"]:
            nouveaux.append(f"DESCRIPTION:{_echapper(champs['description'])}")
    if "echeance" in champs:
        remplaces |= {"DUE", "DURATION"}     # DUE et DURATION s'excluent (RFC 5545)
        e = champs["echeance"]
        if e is not None:
            nouveaux.append(_ligne_due(e))
            # Un début postérieur à la nouvelle échéance rendrait la tâche invalide : on le retire.
            brut = (t.get("DTSTART") or [None])[0]
            if brut:
                try:
                    debut = lire_date(brut[1], brut[0])
                    if _instant(debut) > _instant(e):
                        remplaces.add("DTSTART")
                except ErreurIcal:
                    remplaces.add("DTSTART")
    if "priorite" in champs:
        remplaces.add("PRIORITY")
        if champs["priorite"]:
            nouveaux.append(f"PRIORITY:{max(0, min(9, int(champs['priorite'])))}")
    if "fait" in champs:
        remplaces |= {"STATUS", "COMPLETED", "PERCENT-COMPLETE"}
        if champs["fait"]:
            nouveaux += [f"STATUS:{FAIT}", f"COMPLETED:{h}", "PERCENT-COMPLETE:100"]
        else:
            nouveaux.append(f"STATUS:{A_FAIRE}")

    sortie: list[str] = []
    dans, profondeur = False, 0
    for ligne in _deplier(texte):
        nom, _params, valeur = _decouper(ligne)
        if nom == "BEGIN":
            if valeur.upper() == "VTODO" and not dans:
                dans, profondeur = True, 0
            elif dans:
                profondeur += 1
        elif nom == "END" and dans:
            if valeur.upper() == "VTODO" and profondeur == 0:
                sortie += nouveaux
                dans = False
            else:
                profondeur -= 1
        elif dans and profondeur == 0 and nom in remplaces:
            continue
        sortie.append(ligne)
    return "\r\n".join(_plier(x) for x in sortie) + "\r\n"
