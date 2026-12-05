"""
Briefing « tasse de café » — plan mails/agenda, D8 (27/11/2026)
================================================================
Le résumé du jour d'une personne, lisible à voix haute :

1. `collecter()` lit les FAITS en base (lecture seule) : rendez-vous et anniversaires du jour (agendas
   actifs de la personne), tâches du jour et en retard (7 jours, comme la cloche), mails PRIORITAIRES
   pas encore traités (ses boîtes, vue principale de « Mes mails »), échéances des dossiers dans la
   semaine (planning du foyer) ;
2. `liste_brute()` (PURE) les met en phrases SANS IA. Rien à dire → « Rien de prévu aujourd'hui » ;
3. `generer()` demande à l'IA LOCALE (prompt `assistant.briefing` du registre, usage « resume ») d'en
   faire un petit texte parlé. Jamais GECO : un briefing ne contient que des données personnelles
   (décision D-8). Garde-fous : rien à dire → pas d'IA du tout ; réponse vide, trop longue, ou citant une
   heure absente des faits → on garde la liste (l'IA ne doit RIEN inventer) ;
4. le résultat est rangé dans `briefings` (un par personne et par jour, remplacé).

Généré par le worker (job `briefing`, classe GPU, servi avant les lots : on l'attend devant l'écran)
vers 6 h pour chaque personne qui a un agenda, une liste de tâches ou une boîte mail, et à la demande.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger

log = get_logger(__name__)

TYPE_JOB = "briefing"
CLE_PROMPT = "assistant.briefing"
USAGE_MODELE = "resume_modele"
FUSEAU = ZoneInfo("Europe/Paris")
HEURE_MATIN = 6            # le briefing du jour est préparé à partir de 6 h…
HEURE_LIMITE_MATIN = 12    # …et plus après midi (on ne réveille pas l'IA l'après-midi pour rien)
JOURS_JALONS = 7
MAILS_MAX = 5
MAILS_JOURS = 30
TEXTE_MAX = 1500
TOKENS_REPONSE = 400
RIEN = "Rien de prévu aujourd'hui : ni rendez-vous, ni tâche, ni mail prioritaire."
#: Les jalons des dossiers sont ceux du FOYER : la liste le dit, et l'IA ne doit pas les attribuer.
PREFIXE_FOYER = "Pour le foyer (personne concernée non précisée) :"

_JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
         "octobre", "novembre", "décembre")


def date_parlee(d: date) -> str:
    return f"{_JOURS[d.weekday()]} {d.day}{'ᵉʳ' if d.day == 1 else ''} {_MOIS[d.month - 1]}"


@dataclass
class Faits:
    """Ce que le briefing a le droit de dire. Découplé de l'ORM : `liste_brute` reste PURE et testable."""
    jour: date
    rdv: list[tuple[str | None, str, str | None]] = field(default_factory=list)   # (HH:MM | None, titre, lieu)
    anniversaires: list[str] = field(default_factory=list)
    taches_jour: list[str] = field(default_factory=list)
    taches_retard: list[tuple[str, int]] = field(default_factory=list)              # (titre, jours de retard)
    mails: list[tuple[str, str]] = field(default_factory=list)                      # (expéditeur, objet)
    mails_reste: int = 0
    #: (dans N jours, titre, dossier[, personne concernée]) — sans 4ᵉ élément (ou vide) : le foyer.
    jalons: list[tuple] = field(default_factory=list)
    #: Nom de la personne du briefing (titulaire du jeton). Les rendez-vous, tâches et mails sont les SIENS ;
    #: les jalons des dossiers sont ceux du FOYER, sans personne connue (29/11/2026 : « tu devras passer le
    #: 5e examen prénatal pour ta grossesse », dit à Thomas d'un jalon qui ne le concerne pas).
    titulaire: str | None = None

    def vide(self) -> bool:
        return not (self.rdv or self.anniversaires or self.taches_jour or self.taches_retard or self.mails
                    or self.jalons)


def _quand(n: int) -> str:
    return "aujourd'hui" if n == 0 else "demain" if n == 1 else f"dans {n} jours"


def _enum(elements: list[str]) -> str:
    if len(elements) <= 1:
        return "".join(elements)
    return ", ".join(elements[:-1]) + " et " + elements[-1]


def _heure_parlee(h: str) -> str:
    hh, mm = h.split(":")
    return f"{int(hh)} h" + (f" {mm}" if mm != "00" else "")


def liste_brute(f: Faits) -> str:
    """Les faits en phrases courtes, SANS IA, lisibles à voix haute. PURE."""
    lignes = [f"Bonjour ! Nous sommes {date_parlee(f.jour)}."]
    if f.vide():
        return lignes[0] + " " + RIEN
    if f.rdv:
        morceaux = [(f"à {_heure_parlee(h)}" if h else "toute la journée") + f" : {t}" + (f" ({lieu})" if lieu else "")
                    for h, t, lieu in f.rdv]
        lignes.append(f"Agenda, {len(f.rdv)} rendez-vous : " + " ; ".join(morceaux) + ".")
    else:
        lignes.append("Aucun rendez-vous aujourd'hui.")
    if f.anniversaires:
        lignes.append("Anniversaire : " + _enum(f.anniversaires) + ".")
    if f.taches_jour:
        lignes.append(f"Tâches du jour : {_enum(f.taches_jour)}.")
    if f.taches_retard:
        lignes.append("En retard : " + _enum([f"{t} (depuis {n} jour{'s' if n > 1 else ''})"
                                              for t, n in f.taches_retard]) + ".")
    if f.mails:
        total = len(f.mails) + f.mails_reste
        pluriel = "s" if total > 1 else ""
        lignes.append(f"{total} mail{pluriel} prioritaire{pluriel} à traiter : "
                      + " ; ".join(f"{e}, « {o} »" for e, o in f.mails)
                      + (f", et {f.mails_reste} autre{'s' if f.mails_reste > 1 else ''}" if f.mails_reste else "") + ".")
    if f.jalons:
        # Chaque jalon dit à qui il se rapporte : la personne du briefing (« Dossiers : »), une personne
        # nommée (« Pour Mlb : »), ou le foyer quand personne n'est précisé — jamais deviné.
        groupes: dict[str, list[str]] = {}
        for jl in f.jalons:
            n, t, d = jl[0], jl[1], jl[2]
            qui = personne_jalon(jl)
            if qui is None:
                cle = PREFIXE_FOYER
            elif est_titulaire(qui, f.titulaire):
                cle = "Dossiers :"
            else:
                cle = f"Pour {qui} :"
            groupes.setdefault(cle, []).append(f"{_quand(n)}, {t} (dossier {d})")
        for cle, morceaux in groupes.items():
            lignes.append(f"{cle} " + " ; ".join(morceaux) + ".")
    return "\n".join(lignes)


RIEN_FOYER = f"Aucune échéance des dossiers dans les {JOURS_JALONS} prochains jours."


def liste_foyer(jour: date, jalons: list[tuple]) -> str:
    """
    Le briefing du FOYER (Home Assistant, compte « famille ») : les seules échéances des dossiers, SANS IA,
    et sans tutoyer personne — il s'adresse à la famille. Une échéance sans personne est « pour la famille »,
    une échéance nommée le dit (« Pour Mlb : … »). Jamais d'agenda, de tâche ni de mail (données de
    chacun) : l'agenda « famille », HA le lit lui-même. PURE.
    """
    lignes = [f"Bonjour la famille ! Nous sommes {date_parlee(jour)}."]
    if not jalons:
        return lignes[0] + " " + RIEN_FOYER
    groupes: dict[str, list[str]] = {}
    for jl in jalons:
        qui = personne_jalon(jl)
        cle = "Pour la famille :" if qui is None else f"Pour {qui} :"
        groupes.setdefault(cle, []).append(f"{_quand(jl[0])}, {jl[1]} (dossier {jl[2]})")
    for cle, morceaux in groupes.items():
        lignes.append(f"{cle} " + " ; ".join(morceaux) + ".")
    return "\n".join(lignes)


def personne_jalon(jl: tuple) -> str | None:
    """La personne concernée par un jalon de `Faits.jalons`, ou None (le foyer). PURE."""
    return (str(jl[3]).strip() or None) if len(jl) > 3 and jl[3] else None


def est_titulaire(nom: str | None, titulaire: str | None) -> bool:
    """« Thomas » désigne-t-il la personne du briefing (« Thomas Clément », « thomas »…) ? Comparaison
    prudente : le nom entier, ou son premier mot. Dans le doute, ce n'est PAS elle (pas de tutoiement). PURE."""
    if not nom or not titulaire:
        return False
    a, b = nom.strip().casefold(), titulaire.strip().casefold()
    return a == b or a == b.split()[0] or a.split()[0] == b


def sources(f: Faits) -> list[dict]:
    """
    Les éléments cités, affichés sous le texte et servis à Home Assistant (`elements`) pour qu'il contrôle
    ce que l'IA a résumé. PURE. Chaque élément dit À QUI il se rapporte :
      - `concerne` = « titulaire » (le sien : son agenda, ses tâches, ses mails), « autre » (une personne
        nommée : un anniversaire) ou « inconnue » (un jalon du foyer : on ne devine pas) ;
      - `personne` = le nom quand on le connaît, sinon None ;
      - `date` = AAAA-MM-JJ de l'élément (None pour un mail : sa date de réception n'est pas un rendez-vous).
    """
    moi = f.titulaire
    j = f.jour

    def el(type_: str, titre: str, detail: str, lien: str, concerne: str, personne: str | None, d: date | None):
        return {"type": type_, "titre": titre, "detail": detail, "lien": lien, "concerne": concerne,
                "personne": personne, "date": d.isoformat() if d else None}

    s: list[dict] = []
    s += [el("rdv", t, h or "journée", "/agenda", "titulaire", moi, j) for h, t, _ in f.rdv]
    s += [el("anniversaire", n, "anniversaire", "/agenda", "autre", n, j) for n in f.anniversaires]
    s += [el("tache", t, "aujourd'hui", "/taches", "titulaire", moi, j) for t in f.taches_jour]
    s += [el("tache", t, f"en retard de {n} j", "/taches", "titulaire", moi, j - timedelta(days=n))
          for t, n in f.taches_retard]
    s += [el("mail", o, e, "/mails", "titulaire", moi, None) for e, o in f.mails]
    for jl in f.jalons:
        n, t, d = jl[0], jl[1], jl[2]
        qui = personne_jalon(jl)
        concerne = "inconnue" if qui is None else "titulaire" if est_titulaire(qui, moi) else "autre"
        s.append(el("jalon", t, f"{_quand(n)} · {d}", "/dossiers", concerne, qui, j + timedelta(days=n)))
    return s


_SOURCES_VOIX = {"rdv": "agenda", "anniversaire": "contacts", "tache": "tâches", "mail": "mails",
                 "jalon": "dossier"}


def element_voix(s: dict) -> dict:
    """Un élément de `sources` tel que le reçoit Home Assistant. Un briefing rangé AVANT le 29/11/2026 n'a
    ni `concerne` ni `date` : la personne y est « inconnue », jamais supposée. PURE."""
    source = _SOURCES_VOIX.get(s.get("type"), s.get("type"))
    if s.get("type") == "jalon" and "·" in str(s.get("detail")):
        source += " " + str(s["detail"]).split("·", 1)[1].strip()
    elif s.get("type") == "mail" and s.get("detail"):
        source += f" (de {s['detail']})"
    return {"type": s.get("type"), "titre": s.get("titre"), "concerne": s.get("concerne", "inconnue"),
            "personne": s.get("personne"), "date": s.get("date"), "source": source}


# Une heure écrite « 9 h 30 », « 9h30 », « 09:30 », « 14 h ».
_HEURE = re.compile(r"\b([01]?\d|2[0-3])\s*(?:h|:)\s*([0-5]\d)?(?!\d)")


def _heures(texte: str) -> set[tuple[int, int]]:
    return {(int(h), int(m or 0)) for h, m in _HEURE.findall(texte or "")}


#: Deuxième personne : « tu », « ton », « ta », « tes », « toi », « t' » (t'attend, t'es…).
_TUTOIEMENT = re.compile(r"(?<![\w-])(?:tu|ton|ta|tes|toi|te)(?![\w'’-])|(?<![\w-])t['’]", re.I)
#: Le briefing ne reçoit AUCUNE donnée météo : en parler, c'est inventer (28/11/2026 : « profite de ce
#: samedi ensoleillé »).
_METEO = re.compile(r"ensoleill|\bsoleil\b|\bpluie\b|pluvieu|\bmétéo\b|\bnuage|\borage|beau temps|\bneige", re.I)
_MOTS_VIDES = {"avec", "pour", "dans", "chez", "sans", "sous", "rendez", "vous"}


def _phrases(texte: str) -> list[str]:
    return [p for p in re.split(r"(?<=[.!?…])\s+|\n+", texte) if p.strip()]


def _mots(titre: str) -> set[str]:
    """Mots porteurs d'un titre (4 lettres et plus, sans les mots-outils) : « 5e examen prénatal » → examen, prénatal."""
    return {m for m in re.findall(r"[\wÀ-ÿ]{4,}", titre.casefold()) if m not in _MOTS_VIDES}


def attribue_au_titulaire(texte: str, titre: str) -> bool:
    """Une phrase du texte parle de cet élément (la moitié de ses mots porteurs au moins) en tutoyant. PURE."""
    mots = _mots(titre)
    if not mots:
        return False
    for p in _phrases(texte):
        bas = p.casefold()
        if sum(m in bas for m in mots) * 2 >= len(mots) and _TUTOIEMENT.search(p):
            return True
    return False


def verifier_ia(reponse: str | None, liste: str, faits: Faits | None = None) -> tuple[str | None, str | None]:
    """
    (texte retenu, motif du refus). L'IA est refusée si elle ne dit rien, déborde, cite une HEURE absente
    des faits, parle de la météo (elle n'en sait rien), ou ATTRIBUE à la personne du briefing un élément
    du foyer dont la personne n'est pas connue (« tu devras passer le 5e examen prénatal »). Refusée, c'est
    la liste sans IA qui est servie — elle dit « pour le foyer, personne non précisée ». PURE.
    """
    t = (reponse or "").strip().strip('"').strip()
    t = re.sub(r"^\s*(?:#+|[*>-])\s*", "", t, flags=re.M).replace("**", "")   # pas de Markdown à voix haute
    if len(t) < 20:
        return None, "l'IA n'a rien répondu"
    if len(t) > TEXTE_MAX:
        return None, "réponse de l'IA trop longue"
    if _heures(t) - _heures(liste):
        return None, "l'IA citait une heure absente de l'agenda"
    if _METEO.search(t):
        return None, "l'IA parlait de la météo, qu'elle ne connaît pas"
    if faits is not None:
        for jl in faits.jalons:
            qui, titre = personne_jalon(jl), jl[1]
            if est_titulaire(qui, faits.titulaire):
                continue                     # c'est bien le sien : le tutoiement est juste
            if attribue_au_titulaire(t, titre):
                a_qui = f"de {qui}" if qui else "du foyer"
                return None, f"l'IA attribuait à la personne un élément {a_qui} (« {titre} »)"
    return t, None


# ─── Lecture des faits (lecture seule) ────────────────────────────────────────────────

def _bornes(jour: date) -> tuple[datetime, datetime]:
    a = datetime.combine(jour, time.min, FUSEAU)
    return a, a + timedelta(days=1)


async def collecter(db: AsyncSession, utilisateur_id: uuid.UUID, jour: date) -> Faits:
    from sqlalchemy import func as _func

    from models.agenda import AgendaEvenement, AgendaSource
    from models.contacts import ContactCache
    from models.mail import MailCompte, MailMessage
    from models.taches import Tache, TacheListe
    from services.mail.vues import vue_principale
    from services.agenda import anniversaires
    from services.taches.alertes import JOURS_RETARD, jour_local

    f = Faits(jour=jour)
    a, b = _bornes(jour)

    # Rendez-vous du jour, agendas ACTIFS de la personne (mêmes règles que l'écran Agenda).
    rows = (await db.execute(
        select(AgendaEvenement).join(AgendaSource, AgendaSource.id == AgendaEvenement.source_id)
        .where(AgendaSource.utilisateur_id == utilisateur_id, AgendaSource.actif.is_(True),
               AgendaEvenement.debut < b,
               (AgendaEvenement.fin > a) | ((AgendaEvenement.fin == AgendaEvenement.debut) & (AgendaEvenement.debut >= a)))
        .order_by(AgendaEvenement.journee.desc(), AgendaEvenement.debut))).scalars().all()
    vus: set[tuple] = set()
    for e in rows:
        debut = e.debut if e.debut.tzinfo else e.debut.replace(tzinfo=ZoneInfo("UTC"))
        heure = None if e.journee or debut < a else debut.astimezone(FUSEAU).strftime("%H:%M")
        cle = (heure, (e.titre or "").strip().casefold())
        if cle in vus:          # le même RDV dans deux agendas (perso + partagé)
            continue
        vus.add(cle)
        f.rdv.append((heure, (e.titre or "Sans titre").strip(), (e.lieu or "").strip() or None))

    contacts = (await db.execute(select(ContactCache.id, ContactCache.nom_affiche, ContactCache.anniversaire).where(
        ContactCache.utilisateur_id == utilisateur_id, ContactCache.anniversaire.isnot(None)))).all()
    jour_utc = datetime.combine(jour, time.min, ZoneInfo("UTC"))
    for occ in anniversaires.occurrences(contacts, jour_utc, jour_utc + timedelta(days=1)):
        nom = str(occ.get("titre") or "").removeprefix("Anniversaire de ").strip()
        if nom:
            f.anniversaires.append(nom)

    # Tâches : du jour, et en retard de JOURS_RETARD au plus (au-delà : l'écran Tâches, sans rappel).
    borne = datetime.combine(jour - timedelta(days=JOURS_RETARD + 1), time.min, FUSEAU)
    for titre, echeance, journee in (await db.execute(
            select(Tache.titre, Tache.echeance, Tache.echeance_journee)
            .join(TacheListe, TacheListe.id == Tache.liste_id)
            .where(Tache.utilisateur_id == utilisateur_id, TacheListe.actif.is_(True), Tache.fait.is_(False),
                   Tache.echeance.isnot(None), Tache.echeance >= borne, Tache.echeance < b)
            .order_by(Tache.echeance))).all():
        j = jour_local(echeance, journee)
        if j == jour:
            f.taches_jour.append(titre)
        elif jour - timedelta(days=JOURS_RETARD) <= j < jour:
            f.taches_retard.append((titre, (jour - j).days))

    # Mails PRIORITAIRES pas encore traités, dans la vue principale de « Mes mails ».
    ids = list((await db.execute(select(MailCompte.id).where(MailCompte.utilisateur_id == utilisateur_id))).scalars().all())
    if ids:
        filtre = [MailMessage.compte_id.in_(ids), vue_principale(MailMessage), MailMessage.categorie == "prioritaire",
                  MailMessage.statut.is_(None) | (MailMessage.statut != "traite"),
                  MailMessage.date >= a - timedelta(days=MAILS_JOURS)]
        total = int((await db.execute(select(_func.count()).where(*filtre))).scalar() or 0)
        for m in (await db.execute(select(MailMessage).where(*filtre)
                                   .order_by(MailMessage.date.desc().nullslast()).limit(MAILS_MAX))).scalars().all():
            f.mails.append(((m.expediteur_nom or m.expediteur or "expéditeur inconnu").strip(),
                            (m.objet or "sans objet").strip()))
        f.mails_reste = max(0, total - len(f.mails))

    # Échéances du planning des dossiers (foyer) dans la semaine — les jalons qu'annonce la cloche.
    try:
        f.jalons = await jalons_semaine(db, jour)
    except Exception as e:  # noqa: BLE001 — sans planning lisible, le reste du briefing tient
        log.warning("Briefing : planning des dossiers illisible", erreur=str(e))
    return f


async def jalons_semaine(db: AsyncSession, jour: date) -> list[tuple]:
    """Les échéances des dossiers (planning du FOYER, commun à tous) des JOURS_JALONS prochains jours :
    (dans N jours, titre, dossier, personne concernée | None), triées. Lecture seule."""
    from services.alertes_jalons import _jalons_ouverts
    jalons = []
    for j in await _jalons_ouverts(db):
        if j.date_prevue is None or j.fait or not (j.precise or j.obligatoire):
            continue
        n = (j.date_prevue - jour).days
        if 0 <= n <= JOURS_JALONS:
            jalons.append((n, j.titre, j.dossier_titre, j.concerne))
    jalons.sort(key=lambda x: (x[0], x[1]))      # la personne (None ou texte) ne se compare pas
    return jalons


# ─── Génération ───────────────────────────────────────────────────────────────────────

async def _appel_ollama(prompt: str, modele: str) -> str:
    from services import prompts
    from services.ollama_service import OllamaService
    with prompts.usage_pour(CLE_PROMPT):
        return await OllamaService().generate(prompt, model=modele, num_predict=TOKENS_REPONSE)


async def _nom(db: AsyncSession, utilisateur_id: uuid.UUID) -> str | None:
    """Le nom de la personne du briefing (celui du compte), pour dire à qui se rapportent ses éléments."""
    from models.auth import Utilisateur
    return (await db.execute(select(Utilisateur.nom).where(Utilisateur.id == utilisateur_id))).scalar_one_or_none()


def _dict(b, jour: date) -> dict:
    return {"jour": jour.isoformat(), "texte": b.texte, "liste": b.liste, "sources": b.sources or [],
            "par": b.par, "modele": b.modele, "repli": b.repli,
            "cree_le": b.cree_le.isoformat() if b.cree_le else None}


async def generer(db: AsyncSession, utilisateur_id: uuid.UUID, jour: date | None = None, *, appel=None):
    """Calcule, rédige (IA locale si possible) et range le briefing du jour. Rend la ligne `Briefing`. Engage."""
    from models.briefing import Briefing
    from services import prompts, runtime_config
    from services.ollama_service import est_geco

    jour = jour or datetime.now(FUSEAU).date()
    f = await collecter(db, utilisateur_id, jour)
    f.titulaire = await _nom(db, utilisateur_id)
    liste = liste_brute(f)
    texte, par, modele, repli = liste, "liste", None, None
    if f.vide():
        repli = "rien à résumer"
    else:
        modele = runtime_config.model_for(USAGE_MODELE)
        if not modele:
            repli = "aucun modèle d'IA réglé"
        elif est_geco(modele):
            repli = "un briefing ne part jamais vers GECO"
        else:
            try:
                prompt = prompts.rendre(CLE_PROMPT, jour=date_parlee(jour), faits=liste)
                retenu, repli = verifier_ia(await (appel or _appel_ollama)(prompt, modele), liste, f)
                if retenu:
                    texte, par = retenu, "ia"
            except Exception as e:  # noqa: BLE001 — IA indisponible : la liste, jamais un écran vide
                log.warning("Briefing : IA indisponible, liste sans IA", erreur=str(e))
                repli = "IA indisponible"
    b = (await db.execute(select(Briefing).where(Briefing.utilisateur_id == utilisateur_id,
                                                 Briefing.jour == jour))).scalar_one_or_none()
    if b is None:
        b = Briefing(utilisateur_id=utilisateur_id, jour=jour)
        db.add(b)
    b.texte, b.liste, b.sources, b.par, b.repli = texte, liste, sources(f), par, repli
    b.modele = modele if par == "ia" else None
    b.cree_le = datetime.now(FUSEAU)
    await db.commit()
    log.info("Briefing préparé", par=par, repli=repli)
    return b


async def du_jour(db: AsyncSession, utilisateur_id: uuid.UUID, jour: date | None = None) -> dict:
    """Le briefing du jour tel qu'on le sert : rangé s'il existe, sinon la liste calculée à l'instant (sans IA)."""
    from models.briefing import Briefing
    jour = jour or datetime.now(FUSEAU).date()
    b = (await db.execute(select(Briefing).where(Briefing.utilisateur_id == utilisateur_id,
                                                 Briefing.jour == jour))).scalar_one_or_none()
    if b is not None:
        return _dict(b, jour)
    f = await collecter(db, utilisateur_id, jour)
    f.titulaire = await _nom(db, utilisateur_id)
    liste = liste_brute(f)
    return {"jour": jour.isoformat(), "texte": liste, "liste": liste, "sources": sources(f), "par": "liste",
            "modele": None, "repli": "pas encore préparé aujourd'hui", "cree_le": None}


async def foyer(db: AsyncSession, jour: date | None = None) -> dict:
    """Le briefing du foyer, calculé à l'instant (pas d'IA, rien de rangé) : texte + éléments pour HA."""
    jour = jour or datetime.now(FUSEAU).date()
    jalons = await jalons_semaine(db, jour)
    # `sources` sans titulaire : une échéance nommée → « autre » + la personne, sans nom → « inconnue ».
    elements = [element_voix(s) for s in sources(Faits(jour=jour, jalons=jalons))]
    return {"jour": jour.isoformat(), "texte": liste_foyer(jour, jalons), "par": "liste", "elements": elements}


# ─── Worker : job + préparation du matin ──────────────────────────────────────────────

async def en_cours(db: AsyncSession, utilisateur_id: uuid.UUID) -> bool:
    from models.job import Job
    rows = (await db.execute(select(Job.parametres).where(
        Job.type == TYPE_JOB, Job.statut.in_(("pending", "running"))))).scalars().all()
    return any((p or {}).get("utilisateur_id") == str(utilisateur_id) for p in rows)


async def demander(db: AsyncSession, utilisateur_id: uuid.UUID) -> str | None:
    """Enfile la préparation (sauf si une est déjà en cours). Rend l'id du job, ou None. Engage."""
    from services import job_worker
    if await en_cours(db, utilisateur_id):
        return None
    job_id = await job_worker.enqueue(db, TYPE_JOB, {"utilisateur_id": str(utilisateur_id)})
    await db.commit()
    return job_id


def matin_du(maintenant: datetime) -> bool:
    """Est-ce l'heure de préparer le briefing du jour ? PURE."""
    return HEURE_MATIN <= maintenant.astimezone(FUSEAU).hour < HEURE_LIMITE_MATIN


async def preparer_matin(db: AsyncSession, maintenant: datetime | None = None) -> int:
    """
    Vers 6 h (passe horaire du worker) : enfile le briefing de chaque personne qui a un agenda, une liste
    de tâches ou une boîte mail, et dont celui du jour n'est pas encore prêt. Rend le nombre enfilé.
    """
    from models.agenda import AgendaSource
    from models.briefing import Briefing
    from models.mail import MailCompte
    from models.taches import Tache

    maintenant = maintenant or datetime.now(FUSEAU)
    if not matin_du(maintenant):
        return 0
    jour = maintenant.astimezone(FUSEAU).date()
    personnes: set = set()
    for colonne in (AgendaSource.utilisateur_id, MailCompte.utilisateur_id, Tache.utilisateur_id):
        personnes |= set((await db.execute(select(colonne).distinct())).scalars().all())
    prets = set((await db.execute(select(Briefing.utilisateur_id).where(Briefing.jour == jour))).scalars().all())
    n = 0
    for uid in personnes - prets - {None}:
        if await demander(db, uid):
            n += 1
    if n:
        log.info("Briefings du matin enfilés", nb=n)
    return n


from services.job_worker import JobContext, register  # noqa: E402


@register(TYPE_JOB)
async def handler_briefing(ctx: JobContext) -> dict:
    from database import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        b = await generer(db, uuid.UUID(ctx.parametres["utilisateur_id"]))
        return {"par": b.par, "repli": b.repli}
