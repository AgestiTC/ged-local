"""
iCalendar (RFC 5545) — lecture des VEVENT, dépliage des répétitions, écriture d'un RDV — D5 (26/11/2026)
=======================================================================================================
Sans dépendance iCalendar : on lit ce qu'un agenda Google, Microsoft, Synology ou Radicale publie
(SUMMARY, DTSTART / DTEND / DURATION, TZID, journée entière, RRULE / RDATE / EXDATE, RECURRENCE-ID,
STATUS:CANCELLED) et on rend des OCCURRENCES datées dans une fenêtre — le dépliage des répétitions est
fait par `dateutil.rrule`. Fonctions PURES.

Heures : un instant (`datetime` conscient) est rendu en UTC ; une journée entière garde sa DATE
(`journee=True`, début à 00:00 UTC du jour, fin = lendemain du dernier jour), pour ne jamais glisser
d'un jour selon le fuseau.
"""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from dateutil.rrule import rruleset, rrulestr

FUSEAU_DEFAUT = "Europe/Paris"
OCCURRENCES_MAX = 2000           # par événement répété, dans la fenêtre

# Noms Windows que publient Outlook / Exchange au lieu des noms IANA.
_WINDOWS = {
    "romance standard time": "Europe/Paris", "w. europe standard time": "Europe/Berlin",
    "central europe standard time": "Europe/Budapest", "gmt standard time": "Europe/London",
    "utc": "UTC", "coordinated universal time": "UTC", "eastern standard time": "America/New_York",
    "pacific standard time": "America/Los_Angeles", "central standard time": "America/Chicago",
}


class ErreurIcal(Exception):
    """Contenu illisible (motif en français)."""


# ─── Lecture des lignes ───────────────────────────────────────────────────────────────

def _deplier(texte: str) -> list[str]:
    lignes: list[str] = []
    for brute in texte.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if brute[:1] in (" ", "\t") and lignes:
            lignes[-1] += brute[1:]
        elif brute.strip():
            lignes.append(brute)
    return lignes


def _decouper(ligne: str) -> tuple[str, dict[str, str], str]:
    # Coupe au premier « : » hors guillemets (un paramètre peut valoir TZID="a:b").
    dans_guillemets = False
    tete, valeur = ligne, ""
    for i, car in enumerate(ligne):
        if car == '"':
            dans_guillemets = not dans_guillemets
        elif car == ":" and not dans_guillemets:
            tete, valeur = ligne[:i], ligne[i + 1:]
            break
    parties = tete.split(";")
    params = {}
    for p in parties[1:]:
        cle, _, val = p.partition("=")
        params[cle.upper()] = val.strip('"')
    return parties[0].upper(), params, valeur


def _texte(v: str) -> str:
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) in "nN" else m.group(1), v).strip()


def fuseau(nom: str | None, defaut: str = FUSEAU_DEFAUT):
    """ZoneInfo d'un TZID (IANA, nom Windows, ou « /mozilla.org/…/Europe/Paris ») ; le défaut sinon."""
    if nom:
        brut = nom.strip()
        candidats = [brut, _WINDOWS.get(brut.lower())]
        if brut.count("/") >= 2:
            candidats.append("/".join(brut.rstrip("/").rsplit("/", 2)[-2:]))
        for candidat in candidats:
            if candidat:
                try:
                    return ZoneInfo(candidat)
                except Exception:  # noqa: BLE001 — nom inconnu : candidat suivant
                    continue
    return ZoneInfo(defaut)


def lire_date(valeur: str, params: dict[str, str], defaut: str = FUSEAU_DEFAUT) -> date | datetime:
    """« 20261126 » → date ; « 20261126T090000Z » → UTC ; avec TZID → ce fuseau ; flottant → fuseau par défaut."""
    v = valeur.strip()
    try:
        if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", v):
            return datetime.strptime(v[:8], "%Y%m%d").date()
        if v.endswith("Z"):
            return datetime.strptime(v[:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
        return datetime.strptime(v[:15], "%Y%m%dT%H%M%S").replace(tzinfo=fuseau(params.get("TZID"), defaut))
    except ValueError as e:
        raise ErreurIcal(f"Date illisible : {valeur}") from e


def lire_duree(v: str) -> timedelta:
    """« P1D », « PT1H30M », « -PT15M », « P1W »."""
    m = re.fullmatch(r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", v.strip())
    if not m:
        return timedelta(0)
    signe, s, j, h, mi, se = m.groups()
    d = timedelta(weeks=int(s or 0), days=int(j or 0), hours=int(h or 0), minutes=int(mi or 0), seconds=int(se or 0))
    return -d if signe == "-" else d


def lire_vevents(texte: str) -> list[dict]:
    """Les VEVENT d'un calendrier : {prop: [(params, valeur)…]} (plusieurs RDATE / EXDATE possibles)."""
    if "BEGIN:VCALENDAR" not in texte.upper() and "BEGIN:VEVENT" not in texte.upper():
        raise ErreurIcal("Ce n'est pas un agenda iCalendar (.ics).")
    evenements, courant, profondeur = [], None, 0
    for ligne in _deplier(texte):
        nom, params, valeur = _decouper(ligne)
        if nom == "BEGIN":
            if valeur.upper() == "VEVENT" and courant is None:
                courant, profondeur = {}, 0
            elif courant is not None:
                profondeur += 1          # VALARM… dans un VEVENT : ignoré
            continue
        if nom == "END":
            if courant is not None:
                if valeur.upper() == "VEVENT" and profondeur == 0:
                    evenements.append(courant)
                    courant = None
                else:
                    profondeur -= 1
            continue
        if courant is not None and profondeur == 0:
            courant.setdefault(nom, []).append((params, valeur))
    return evenements


def _un(ev: dict, nom: str) -> tuple[dict, str] | None:
    return (ev.get(nom) or [None])[0]


def _valeur(ev: dict, nom: str) -> str:
    x = _un(ev, nom)
    return x[1] if x else ""


# ─── Participants ─────────────────────────────────────────────────────────────────────

_REPONSES = {"ACCEPTED": "accepte", "DECLINED": "refuse", "TENTATIVE": "peut-etre", "NEEDS-ACTION": "en-attente"}


def participants(ev: dict, limite: int = 50) -> list[dict]:
    """ORGANIZER + ATTENDEE d'un VEVENT : [{nom, email, organisateur, reponse}], une ligne par personne
    (l'organisateur figure souvent aussi parmi les invités). Les salles et ressources sont écartées."""
    sortie: list[dict] = []
    vus: dict[str, dict] = {}
    for prop in ("ORGANIZER", "ATTENDEE"):
        for params, valeur in ev.get(prop) or []:
            if params.get("CUTYPE", "").upper() in ("ROOM", "RESOURCE"):
                continue
            v = valeur.strip()
            email = v[7:].strip().lower() if v.lower().startswith("mailto:") else None
            if email and "@" not in email:
                email = None
            nom = _texte(params.get("CN", "")) or None
            if not email and not nom:
                continue
            reponse = _REPONSES.get(params.get("PARTSTAT", "").upper()) if prop == "ATTENDEE" else None
            cle = email or (nom or "").lower()
            if cle in vus:
                deja = vus[cle]
                deja["nom"] = deja["nom"] or nom
                deja["reponse"] = deja["reponse"] or reponse
                continue
            p = {"nom": nom, "email": email, "organisateur": prop == "ORGANIZER", "reponse": reponse}
            vus[cle] = p
            sortie.append(p)
    return sortie[:limite]


# ─── Occurrences ──────────────────────────────────────────────────────────────────────

def _comme_instant(d: date | datetime) -> datetime:
    """Une date de journée entière → 00:00 UTC ce jour-là (comparaisons et stockage homogènes)."""
    if isinstance(d, datetime):
        return d.astimezone(timezone.utc)
    return datetime.combine(d, time(0), tzinfo=timezone.utc)


def _cle_occurrence(d: date | datetime) -> str:
    return d.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ") if isinstance(d, datetime) else d.strftime("%Y%m%d")


def _regle(valeur: str, debut: date | datetime) -> str:
    """dateutil refuse un UNTIL sans « Z » quand DTSTART a un fuseau (et l'inverse) : on l'aligne."""
    conscient = isinstance(debut, datetime) and debut.tzinfo is not None

    def corriger(m):
        u = m.group(1)
        if conscient and not u.endswith("Z"):
            u = u + "T235959Z" if len(u) == 8 else u + "Z"
        elif not conscient and u.endswith("Z"):
            u = u[:-1]
        return f"UNTIL={u}"
    return re.sub(r"UNTIL=([0-9TZ]+)", corriger, valeur)


def _date_seule(x: date | datetime) -> date:
    return x.date() if isinstance(x, datetime) else x


def occurrences(texte: str, debut_fenetre: datetime, fin_fenetre: datetime,
                defaut: str = FUSEAU_DEFAUT) -> list[dict]:
    """Toutes les occurrences qui chevauchent [debut_fenetre, fin_fenetre[ (instants conscients)."""
    maitres, exceptions = [], {}
    for ev in lire_vevents(texte):
        if _un(ev, "DTSTART") is None:
            continue
        rid = _un(ev, "RECURRENCE-ID")
        if rid:
            exceptions[(_valeur(ev, "UID").strip(), _cle_occurrence(lire_date(rid[1], rid[0], defaut)))] = ev
        else:
            maitres.append(ev)

    sortie: list[dict] = []

    def ajouter(ev: dict, d0: date | datetime, recurrent: bool) -> None:
        if _valeur(ev, "STATUS").strip().upper() == "CANCELLED":
            return
        p0, v0 = _un(ev, "DTSTART")
        debut_ev = lire_date(v0, p0, defaut)
        fin_brute = _un(ev, "DTEND")
        if fin_brute:
            duree = _comme_instant(lire_date(fin_brute[1], fin_brute[0], defaut)) - _comme_instant(debut_ev)
        elif _un(ev, "DURATION"):
            duree = lire_duree(_valeur(ev, "DURATION"))
        else:
            duree = timedelta(days=1) if not isinstance(debut_ev, datetime) else timedelta(0)
        journee = not isinstance(d0, datetime)
        debut = _comme_instant(d0)
        fin = debut + max(duree, timedelta(0))
        if fin <= debut and journee:
            fin = debut + timedelta(days=1)
        # Chevauchement de la fenêtre (un RDV de durée nulle compte s'il tombe dedans).
        if not (debut < fin_fenetre and (fin > debut_fenetre or (fin == debut and debut >= debut_fenetre))):
            return
        sortie.append({
            "uid": _valeur(ev, "UID").strip() or None,
            "occurrence": _cle_occurrence(d0) if recurrent else None,
            "titre": _texte(_valeur(ev, "SUMMARY")) or "(sans titre)",
            "debut": debut, "fin": fin, "journee": journee, "recurrent": recurrent,
            "lieu": _texte(_valeur(ev, "LOCATION")) or None,
            "description": _texte(_valeur(ev, "DESCRIPTION")) or None,
            "participants": participants(ev),
        })

    for ev in maitres:
        p0, v0 = _un(ev, "DTSTART")
        d0 = lire_date(v0, p0, defaut)
        uid = _valeur(ev, "UID").strip()
        regles = ev.get("RRULE") or []
        rdates = ev.get("RDATE") or []
        if not regles and not rdates:
            ajouter(ev, d0, False)
            continue
        conscient = isinstance(d0, datetime)
        dtstart = d0 if conscient else datetime.combine(d0, time(0))
        ens = rruleset()
        try:
            for _p, r in regles:
                ens.rrule(rrulestr(_regle(r, d0), dtstart=dtstart))
            for p, v in rdates:
                for morceau in v.split(","):
                    x = lire_date(morceau, p, defaut)
                    ens.rdate(x if conscient and isinstance(x, datetime)
                              else datetime.combine(_date_seule(x), time(0), tzinfo=d0.tzinfo if conscient else None))
            for p, v in ev.get("EXDATE") or []:
                for morceau in v.split(","):
                    x = lire_date(morceau, p, defaut)
                    ens.exdate(x if conscient and isinstance(x, datetime)
                               else datetime.combine(_date_seule(x), time(0), tzinfo=d0.tzinfo if conscient else None))
        except (ValueError, TypeError, ErreurIcal):
            # Règle illisible : on garde au moins la première occurrence plutôt que de tout perdre.
            ajouter(ev, d0, False)
            continue
        # Fenêtre élargie : une occurrence commencée avant la fenêtre peut encore y durer.
        a, b = debut_fenetre - timedelta(days=31), fin_fenetre
        if not conscient:
            a, b = a.replace(tzinfo=None), b.replace(tzinfo=None)
        for n, x in enumerate(ens.between(a, b, inc=True)):
            if n >= OCCURRENCES_MAX:
                break
            occ = x if conscient else x.date()
            cle = _cle_occurrence(occ)
            if (uid, cle) in exceptions:
                remplacant = exceptions.pop((uid, cle))
                p1, v1 = _un(remplacant, "DTSTART")
                ajouter(remplacant, lire_date(v1, p1, defaut), True)
            else:
                ajouter(ev, occ, True)
    # Exceptions dont la date d'origine est hors fenêtre mais qui ont été déplacées dedans.
    for ev in exceptions.values():
        p1, v1 = _un(ev, "DTSTART")
        ajouter(ev, lire_date(v1, p1, defaut), True)
    sortie.sort(key=lambda o: o["debut"])
    return sortie


# ─── Écriture d'un rendez-vous ────────────────────────────────────────────────────────

def _echapper(v: str) -> str:
    return v.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def _plier(ligne: str) -> str:
    if len(ligne.encode("utf-8")) <= 75:
        return ligne
    morceaux, courant = [], ""
    for car in ligne:
        limite = 75 if not morceaux else 74
        if len((courant + car).encode("utf-8")) > limite:
            morceaux.append(courant)
            courant = car
        else:
            courant += car
    morceaux.append(courant)
    return "\r\n ".join(morceaux)


def creer_evenement(*, titre: str, debut: datetime | date, fin: datetime | date, lieu: str | None = None,
                    description: str | None = None, uid: str | None = None,
                    maintenant: datetime | None = None) -> tuple[str, str]:
    """(VCALENDAR d'un seul VEVENT, uid). `date` = journée entière (fin exclusive) ; `datetime` conscient sinon."""
    uid = uid or f"{uuid.uuid4()}@matotheque"
    maintenant = maintenant or datetime.now(timezone.utc)
    if isinstance(debut, datetime):
        d = ["DTSTART:" + debut.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
             "DTEND:" + fin.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")]
    else:
        d = ["DTSTART;VALUE=DATE:" + debut.strftime("%Y%m%d"), "DTEND;VALUE=DATE:" + fin.strftime("%Y%m%d")]
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Matotheque//Agenda//FR", "BEGIN:VEVENT", f"UID:{uid}",
              "DTSTAMP:" + maintenant.strftime("%Y%m%dT%H%M%SZ"), *d, f"SUMMARY:{_echapper(titre)}"]
    if lieu:
        lignes.append(f"LOCATION:{_echapper(lieu)}")
    if description:
        lignes.append(f"DESCRIPTION:{_echapper(description)}")
    lignes += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_plier(x) for x in lignes) + "\r\n", uid


# Champs que le formulaire de Matothèque réécrit ; tout le reste du VEVENT (alarmes, participants,
# catégories posées depuis le téléphone…) est recopié tel quel.
_REECRITS = {"SUMMARY", "DTSTART", "DTEND", "DURATION", "LOCATION", "DESCRIPTION", "X-ALT-DESC",
             "DTSTAMP", "LAST-MODIFIED", "SEQUENCE"}


def modifier_evenement(texte: str, *, titre: str, debut: datetime | date, fin: datetime | date,
                       lieu: str | None = None, description: str | None = None,
                       maintenant: datetime | None = None) -> str:
    """
    Le VCALENDAR `texte` (UN rendez-vous, non répété) avec titre / dates / lieu / note remplacés et
    SEQUENCE incrémentée. Lève ErreurIcal si la ressource n'est pas modifiable ici (répétition, plusieurs
    événements). `date` = journée entière (fin exclusive), `datetime` conscient sinon.
    """
    vevents = lire_vevents(texte)
    if len(vevents) != 1:
        raise ErreurIcal("Cette ressource contient plusieurs événements : modifiez-la depuis votre agenda.")
    ev = vevents[0]
    if any(k in ev for k in ("RRULE", "RDATE", "RECURRENCE-ID")):
        raise ErreurIcal("Rendez-vous répété : modifiez-le depuis votre agenda (téléphone ou Synology).")
    try:
        sequence = int(_valeur(ev, "SEQUENCE") or 0) + 1
    except ValueError:
        sequence = 1
    maintenant = maintenant or datetime.now(timezone.utc)
    horodatage = maintenant.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if isinstance(debut, datetime):
        dates = ["DTSTART:" + debut.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
                 "DTEND:" + fin.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")]
    else:
        dates = ["DTSTART;VALUE=DATE:" + debut.strftime("%Y%m%d"), "DTEND;VALUE=DATE:" + fin.strftime("%Y%m%d")]
    nouveaux = [f"DTSTAMP:{horodatage}", f"LAST-MODIFIED:{horodatage}", f"SEQUENCE:{sequence}", *dates,
                f"SUMMARY:{_echapper(titre)}"]
    if lieu:
        nouveaux.append(f"LOCATION:{_echapper(lieu)}")
    if description:
        nouveaux.append(f"DESCRIPTION:{_echapper(description)}")

    sortie: list[str] = []
    dans_vevent, profondeur = False, 0
    for ligne in _deplier(texte):
        nom, _params, valeur = _decouper(ligne)
        if nom == "BEGIN":
            if valeur.upper() == "VEVENT" and not dans_vevent:
                dans_vevent, profondeur = True, 0
            elif dans_vevent:
                profondeur += 1
        elif nom == "END" and dans_vevent:
            if valeur.upper() == "VEVENT" and profondeur == 0:
                sortie += nouveaux
                dans_vevent = False
            else:
                profondeur -= 1
        elif dans_vevent and profondeur == 0 and nom in _REECRITS:
            continue
        sortie.append(ligne)
    return "\r\n".join(_plier(x) for x in sortie) + "\r\n"
