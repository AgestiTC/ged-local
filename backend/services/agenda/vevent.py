"""
Événements iCalendar des jalons — plan cohérence-structure, étape 11, lot E
===========================================================================
Écriture ICS d'un jalon (échappement, pliage à 75 octets, VEVENT), déplacée de `routers/dossiers.py`.
Distinct de `services/agenda/ical.py` (lecture/parsing) : ne pas les fusionner.
"""
from datetime import date, timedelta

from models.jalon import Jalon
from services.jalon_seed import CATEGORIES
from services.jalons_planning import date_prevue


def ics_echapper(texte: str) -> str:
    """
    Échappement iCalendar (RFC 5545 §3.3.11) : la barre oblique inverse d'abord, sinon on
    ré-échapperait celles qu'on vient d'introduire. Les retours à la ligne deviennent `\\n`.
    """
    return (texte.replace("\\", "\\\\").replace(";", "\\;")
                 .replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n"))


def ics_ligne(nom: str, valeur: str) -> str:
    """
    Une ligne ICS, repliée à 75 OCTETS (pas 75 caractères — un « é » en pèse deux, et un
    repli au mauvais endroit casse le fichier chez certains clients). Les lignes suivantes
    commencent par une espace, c'est la convention de pliage.
    """
    texte = f"{nom}:{valeur}"
    if len(texte.encode("utf-8")) <= 75:
        return texte

    # On parcourt les CARACTÈRES en comptant leurs octets, plutôt que l'inverse : découper
    # un flux d'octets oblige à rattraper les coupes au milieu d'un caractère multi-octets,
    # et ce rattrapage débordait de la limite (constaté sur l'export réel, une ligne à
    # 77 octets). En raisonnant par caractère, le dépassement est impossible par construction.
    morceaux: list[str] = []
    courant, taille = "", 0
    limite = 75                       # les lignes suivantes portent une espace de continuation
    for caractere in texte:
        poids = len(caractere.encode("utf-8"))
        if taille + poids > limite:
            morceaux.append(courant)
            courant, taille, limite = "", 0, 74
        courant += caractere
        taille += poids
    morceaux.append(courant)
    return "\r\n ".join(morceaux)


def fin_creneau(debut: str, fin: str | None) -> str:
    """
    Heure de fin d'un créneau « HH:MM ». Sans heure de fin saisie, ou si elle ne suit pas le
    début (saisie inversée, rendez-vous à cheval sur minuit), on compte **une heure** : un
    événement de durée nulle ou négative est refusé par plusieurs agendas à l'import.
    """
    if fin and fin > debut:
        return fin
    h, m = (int(x) for x in debut.split(":"))
    # Le jour ne déborde pas : un rendez-vous à 23h30 finit à 23h59, pas à 00h30 la veille
    # au soir — une fin antérieure au début fait rejeter l'événement à l'import.
    return f"{h + 1:02d}:{m:02d}" if h < 23 else "23:59"


def vevent(j: Jalon, ancre: date | None, horodatage: str) -> list[str]:
    """
    Un jalon en événement iCalendar. Liste **vide** s'il n'a aucune date — il n'y a alors
    rien à poser dans un agenda, et un VEVENT sans DTSTART est invalide.

    Deux formes, et la distinction est celle de toute l'application : un rendez-vous PRIS à
    une heure connue sort **horodaté et opaque** (il occupe l'agenda) ; un repère de période
    sort en **journée entière et transparent**, avec la mention « (période) » dans son titre.
    Maquiller le second en premier ferait courir des rendez-vous imaginaires.

    `UID` stable (l'identifiant du jalon) : réimporter **met à jour** au lieu de dupliquer.
    C'est ce qui rend l'export réutilisable après chaque modification.
    """
    iso_date, precise = date_prevue(j, ancre)
    if not iso_date:
        return []
    debut = date.fromisoformat(iso_date)

    description = []
    if j.detail:
        description.append(j.detail)
    if j.echeance:
        description.append(f"Échéance : {j.echeance}")
    if not precise:
        description.append("Date approximative : ce jalon marque une PÉRIODE (le mois "
                           "indiqué), pas un rendez-vous fixé.")
    if j.url:
        description.append(j.url)

    lignes = [
        "BEGIN:VEVENT",
        ics_ligne("UID", f"jalon-{j.id}@matotheque"),
        ics_ligne("DTSTAMP", horodatage),
    ]
    # Heures écrites SANS `Z` ni fuseau (« temps local flottant », RFC 5545 §3.3.5) :
    # 13h à la maternité doit rester 13h, quel que soit le fuseau de l'agenda qui importe.
    if j.heure_debut:
        fin = fin_creneau(j.heure_debut, j.heure_fin)
        lignes += [
            ics_ligne("DTSTART", f"{debut.strftime('%Y%m%d')}T{j.heure_debut.replace(':', '')}00"),
            ics_ligne("DTEND", f"{debut.strftime('%Y%m%d')}T{fin.replace(':', '')}00"),
            ics_ligne("SUMMARY", ics_echapper(j.titre)),
            ics_ligne("CATEGORIES", ics_echapper(CATEGORIES.get(j.categorie, j.categorie))),
            "TRANSP:OPAQUE",
        ]
    else:
        # Une PÉRIODE (congé posé avec son dernier jour, 25/12/2026) court jusqu'à `date_fin` ; sinon un seul
        # jour. Fin exclusive le lendemain : c'est ainsi qu'on dit « journée(s) entière(s) ».
        dernier = j.date_fin if (precise and j.date_fin and j.date_fin >= debut) else debut
        lignes += [
            ics_ligne("DTSTART;VALUE=DATE", debut.strftime("%Y%m%d")),
            ics_ligne("DTEND;VALUE=DATE", (dernier + timedelta(days=1)).strftime("%Y%m%d")),
            ics_ligne("SUMMARY", ics_echapper(j.titre + ("" if precise else " (période)"))),
            ics_ligne("CATEGORIES", ics_echapper(CATEGORIES.get(j.categorie, j.categorie))),
            # Informatif : ne doit pas marquer l'agenda comme occupé.
            "TRANSP:TRANSPARENT",
        ]
    if description:
        lignes.append(ics_ligne("DESCRIPTION", ics_echapper("\n\n".join(description))))
    if j.url:
        lignes.append(ics_ligne("URL", j.url))
    lignes.append("END:VEVENT")
    return lignes
