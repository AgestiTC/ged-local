"""
/api/agenda — l'agenda unique — plan mails/agenda, D5 (26/11/2026)
==================================================================
Sources en LECTURE (agendas CalDAV des comptes DAV, abonnements iCal par adresse), fusionnées dans une
seule vue ; les rendez-vous créés ici s'écrivent dans l'« agenda Matothèque » (une source CalDAV
choisie par l'utilisateur), donc sur le Synology, donc sur le téléphone. Retirer une source efface sa
copie locale, jamais rien chez le fournisseur. Chacun ne voit que SES sources (404 sinon).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Text, case, cast, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.agenda import AgendaEvenement, AgendaPublication, AgendaSource
from models.contacts import ContactCache
from models.dav import DavCompte
from models.dossier import DossierThematique
from models.jalon import Jalon
from models.mail import MailCompte
from services.acces import exiger_utilisateur
from services import crypto
from services.agenda import anniversaires, creation, ical, synchro
from services.dav import carnet
from services.dav.client import ErreurDav
from services.mail import depuis_mail

log = get_logger(__name__)
router = APIRouter()

COULEURS = ("#2563eb", "#16a34a", "#d97706", "#db2777", "#7c3aed", "#0d9488", "#dc2626", "#4b5563")
MOTIF_COULEUR = r"^#[0-9a-fA-F]{6}$"


class SourceIcsIn(BaseModel):
    libelle: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=10, max_length=2000)
    couleur: str | None = Field(default=None, pattern=MOTIF_COULEUR)
    intervalle_minutes: int = Field(default=60, ge=15, le=1440)


class SourceCaldavIn(BaseModel):
    dav_compte_id: str
    url: str = Field(min_length=8, max_length=2000)
    libelle: str | None = Field(default=None, max_length=100)
    couleur: str | None = Field(default=None, pattern=MOTIF_COULEUR)


class SourcePatch(BaseModel):
    libelle: str | None = Field(default=None, min_length=1, max_length=100)
    couleur: str | None = Field(default=None, pattern=MOTIF_COULEUR)
    actif: bool | None = None
    ecriture: bool | None = None
    # Ouvrir cet agenda CalDAV aux RDV créés ici (en plus de l'agenda Matothèque, qui l'est toujours).
    inscriptible: bool | None = None
    intervalle_minutes: int | None = Field(default=None, ge=15, le=1440)
    # Dossiers dont les jalons datés partent dans l'agenda Matothèque (D5b) ; [] = aucun.
    jalons_dossiers: list[str] | None = Field(default=None, max_length=100)


class EvenementIn(BaseModel):
    titre: str = Field(min_length=1, max_length=300)
    journee: bool = False
    # Journée entière : « AAAA-MM-JJ » (fin INCLUSE) ; sinon instants ISO 8601 avec fuseau.
    debut: str = Field(min_length=10, max_length=40)
    fin: str = Field(min_length=10, max_length=40)
    lieu: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    # D5c : RDV créé DEPUIS un mail (un de mes mails) — le lien est gardé ; ignoré à la modification.
    mail_id: str | None = None
    # Agenda où poser le RDV (un des miens, ouvert à l'écriture) ; absent = l'agenda Matothèque. Ignoré à la
    # modification : un RDV ne change pas d'agenda ici.
    source_id: str | None = None


def _ouvert(s: AgendaSource) -> bool:
    """Matothèque peut-elle écrire dans cet agenda ? L'agenda Matothèque toujours ; un autre agenda CalDAV
    seulement si son propriétaire l'a ouvert (`inscriptible`). Un abonnement iCal, jamais."""
    return s.type == "caldav" and bool(s.ecriture or s.inscriptible)


def _source_dict(s: AgendaSource) -> dict:
    return {"id": str(s.id), "type": s.type, "libelle": s.libelle, "couleur": s.couleur, "actif": s.actif,
            "ecriture": s.ecriture, "inscriptible": bool(s.inscriptible), "dav_compte_id": str(s.dav_compte_id) if s.dav_compte_id else None,
            "url": s.url if s.type == "caldav" else None,   # l'adresse iCal secrète n'est jamais rendue
            "intervalle_minutes": s.intervalle_minutes, "erreur": s.erreur,
            "jalons_dossiers": list(s.jalons_dossiers or []),
            # Relu par un lien iCal (le lien, secret, n'est jamais rendu) — 30/11/2026, PRO-MIS.
            "lecture_ical": bool(s.url_lecture_chiffree),
            # Lu par liste (DAVx⁵), posé seul après un dépassement de délai — 02/12/2026.
            "lecture_liste": bool(s.lecture_liste),
            "derniere_synchro": s.derniere_synchro.isoformat() if s.derniere_synchro else None}


def _est_jalon(e: AgendaEvenement) -> bool:
    """Jalon de dossier publié par Matothèque (D5b) : il se modifie dans le dossier, pas dans l'agenda —
    sinon la passe suivante le réécrirait, ou le croirait encore publié après une suppression."""
    return bool(e.href) and e.href.rstrip("/").rsplit("/", 1)[-1].startswith("matotheque-jalon-")


class Annuaire:
    """Qui est derrière une adresse : mes contacts (e-mail → fiche) et mes propres adresses (boîtes mail,
    comptes DAV). Chargé une fois par requête, puis consulté pour chaque participant."""

    def __init__(self, contacts: dict[str, tuple[str, str]], moi: set[str]):
        self.contacts, self.moi = contacts, moi

    def participants(self, liste: list | None) -> list[dict]:
        sortie = []
        for p in liste or []:
            email = (p.get("email") or "").lower()
            fiche = self.contacts.get(email) if email else None
            sortie.append({**p, "moi": bool(email) and email in self.moi,
                           "contact_id": fiche[0] if fiche else None, "contact_nom": fiche[1] if fiche else None})
        return sortie


async def _annuaire(db: AsyncSession, qui) -> Annuaire:
    contacts: dict[str, tuple[str, str]] = {}
    for cid, nom, emails in (await db.execute(select(ContactCache.id, ContactCache.nom_affiche, ContactCache.emails)
                                              .where(ContactCache.utilisateur_id == qui.id)
                                              .order_by(ContactCache.nom_affiche))).all():
        for e in emails or []:
            contacts.setdefault(str(e).strip().lower(), (str(cid), nom))
    moi = {str(a).strip().lower() for a in (await db.execute(
        select(MailCompte.adresse).where(MailCompte.utilisateur_id == qui.id))).scalars().all() if a}
    moi |= {str(i).strip().lower() for i in (await db.execute(
        select(DavCompte.identifiant).where(DavCompte.utilisateur_id == qui.id))).scalars().all() if i and "@" in i}
    return Annuaire(contacts, moi)


def _evenement_dict(e: AgendaEvenement, s: AgendaSource, annuaire: Annuaire | None = None,
                    mail: dict | None = None) -> dict:
    jalon = _est_jalon(e)
    editable = bool(_ouvert(s) and e.href and not e.recurrent and not jalon)
    return {"id": str(e.id), "source_id": str(e.source_id), "source": s.libelle, "couleur": s.couleur,
            "titre": e.titre, "debut": e.debut.isoformat(), "fin": e.fin.isoformat(), "journee": e.journee,
            "recurrent": e.recurrent, "lieu": e.lieu, "description": e.description, "jalon": jalon,
            "supprimable": editable, "modifiable": editable,
            "participants": (annuaire or Annuaire({}, set())).participants(e.participants),
            # D5c : le mail d'où vient ce RDV (objet, expéditeur ; `mail_id` nul si le mail a quitté le cache).
            "mail": mail}


async def _mes_sources(db: AsyncSession, qui) -> list[AgendaSource]:
    return list((await db.execute(select(AgendaSource).where(AgendaSource.utilisateur_id == qui.id)
                                  .order_by(AgendaSource.created_at))).scalars().all())


async def _la_mienne(db: AsyncSession, sid: str, qui) -> AgendaSource:
    try:
        s = await db.get(AgendaSource, uuid.UUID(sid))
    except ValueError:
        s = None
    if s is None or s.utilisateur_id != qui.id:
        raise HTTPException(404, "Agenda introuvable")
    return s


def _couleur_libre(sources: list[AgendaSource]) -> str:
    prises = {s.couleur for s in sources}
    return next((c for c in COULEURS if c not in prises), COULEURS[len(sources) % len(COULEURS)])


def _agendas_dav(compte: DavCompte) -> list[dict]:
    return [c for c in (compte.collections or [])
            if c.get("type") == "agenda" and c.get("url") and "VEVENT" in (c.get("composants") or ["VEVENT"])]


async def _synchro_immediate(db: AsyncSession, s: AgendaSource) -> str | None:
    """Synchro tout de suite ; un échec est noté sur la source (et rendu), pas levé."""
    sid = s.id
    try:
        await synchro.synchroniser_source(db, s)
        return None
    except ErreurDav as e:
        await db.rollback()
        s = await db.get(AgendaSource, sid)
        s.erreur, s.derniere_synchro = str(e), datetime.now(timezone.utc)
        await db.commit()
        return str(e)


@router.get("/agenda/sources", tags=["Agenda"])
async def lister_sources(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Mes agendas affichés + les agendas CalDAV de mes comptes DAV qu'on peut encore ajouter."""
    sources = await _mes_sources(db, qui)
    deja = {(str(s.dav_compte_id), s.url) for s in sources if s.type == "caldav"}
    comptes = (await db.execute(select(DavCompte).where(DavCompte.utilisateur_id == qui.id))).scalars().all()
    disponibles = [{"dav_compte_id": str(c.id), "compte": c.libelle, "url": a["url"], "nom": a.get("nom")}
                   for c in comptes for a in _agendas_dav(c) if (str(c.id), a["url"]) not in deja]
    return {"sources": [_source_dict(s) for s in sources], "disponibles": disponibles,
            "dossiers": await _dossiers_avec_jalons(db)}


async def _dossiers_avec_jalons(db: AsyncSession) -> list[dict]:
    """Dossiers qui ont des jalons, avec le nombre de ceux qui portent une date précise (publiables)."""
    dates = func.sum(case((or_(Jalon.date_reelle.isnot(None), Jalon.sa.isnot(None)), 1), else_=0))
    rows = (await db.execute(
        select(DossierThematique.id, DossierThematique.titre, dates)
        .join(Jalon, Jalon.dossier_id == DossierThematique.id)
        .group_by(DossierThematique.id, DossierThematique.titre).order_by(DossierThematique.titre))).all()
    return [{"id": str(i), "titre": t, "jalons_dates": int(n or 0)} for i, t, n in rows]


@router.post("/agenda/sources/ics", status_code=201, tags=["Agenda"])
async def ajouter_ics(body: SourceIcsIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Abonnement iCal : l'adresse est LUE une première fois (et refusée si ce n'est pas un agenda)
    avant d'être enregistrée, chiffrée. SORTIE INTERNET : le navigateur l'a fait confirmer."""
    try:
        url = synchro.normaliser_url_ics(body.url)
        debut, fin = synchro.fenetre()
        ical.occurrences(await synchro.telecharger_ics(url), debut, fin)
    except ErreurDav as e:
        raise HTTPException(422, str(e)) from e
    except ical.ErreurIcal as e:
        raise HTTPException(422, f"{e} Vérifiez qu'il s'agit bien de l'adresse « au format iCal ».") from e
    sources = await _mes_sources(db, qui)
    s = AgendaSource(utilisateur_id=qui.id, type="ics", libelle=body.libelle.strip(),
                     couleur=body.couleur or _couleur_libre(sources), url_chiffree=crypto.encrypt(url),
                     intervalle_minutes=body.intervalle_minutes)
    db.add(s)
    await db.commit()
    sid = s.id
    erreur = await _synchro_immediate(db, s)
    log.info("Abonnement iCal ajouté", source=str(sid))
    return {**_source_dict(await db.get(AgendaSource, sid)), "erreur": erreur}


@router.post("/agenda/sources/caldav", status_code=201, tags=["Agenda"])
async def ajouter_caldav(body: SourceCaldavIn, db: AsyncSession = Depends(get_db),
                         qui=Depends(exiger_utilisateur)) -> dict:
    """Un agenda d'un de MES comptes DAV (découvert par « Tester »). Le premier devient l'agenda Matothèque."""
    try:
        compte = await db.get(DavCompte, uuid.UUID(body.dav_compte_id))
    except ValueError:
        compte = None
    if compte is None or compte.utilisateur_id != qui.id:
        raise HTTPException(404, "Compte introuvable")
    agenda = next((a for a in _agendas_dav(compte) if a["url"] == body.url), None)
    if agenda is None:
        raise HTTPException(404, "Agenda introuvable dans ce compte (cliquez « Tester » sur le compte ?)")
    sources = await _mes_sources(db, qui)
    if any(s.type == "caldav" and s.dav_compte_id == compte.id and s.url == body.url for s in sources):
        raise HTTPException(409, "Cet agenda est déjà affiché")
    s = AgendaSource(utilisateur_id=qui.id, type="caldav",
                     libelle=(body.libelle or agenda.get("nom") or "Agenda").strip(),
                     couleur=body.couleur or _couleur_libre(sources), dav_compte_id=compte.id, url=body.url,
                     intervalle_minutes=15, ecriture=not any(x.ecriture for x in sources))
    db.add(s)
    await db.commit()
    sid = s.id
    erreur = await _synchro_immediate(db, s)
    return {**_source_dict(await db.get(AgendaSource, sid)), "erreur": erreur}


@router.patch("/agenda/sources/{sid}", tags=["Agenda"])
async def modifier_source(sid: str, body: SourcePatch, db: AsyncSession = Depends(get_db),
                          qui=Depends(exiger_utilisateur)) -> dict:
    s = await _la_mienne(db, sid, qui)
    if (body.ecriture or body.inscriptible) and s.type != "caldav":
        raise HTTPException(422, "Seul un agenda CalDAV (Synology) peut recevoir les rendez-vous créés ici.")
    if body.ecriture and not s.ecriture:
        # Le choix des dossiers publiés suit l'agenda Matothèque quand on en change ; l'ancien fera le
        # ménage de ses jalons à la prochaine synchro de l'agenda courant (services/agenda/jalons.py).
        ancienne = next((x for x in await _mes_sources(db, qui) if x.ecriture and x.id != s.id), None)
        if ancienne is not None and not s.jalons_dossiers:
            s.jalons_dossiers = list(ancienne.jalons_dossiers or [])
        await db.execute(update(AgendaSource).where(AgendaSource.utilisateur_id == qui.id, AgendaSource.id != s.id)
                         .values(ecriture=False))
    if body.jalons_dossiers is not None:
        if not (s.ecriture or body.ecriture):
            raise HTTPException(422, "Les jalons des dossiers ne se publient que dans l'agenda Matothèque.")
        try:
            voulus = sorted({str(uuid.UUID(x)) for x in body.jalons_dossiers})
        except ValueError as e:
            raise HTTPException(422, "Identifiant de dossier invalide") from e
        if voulus:
            connus = {str(i) for i in (await db.execute(select(DossierThematique.id).where(
                DossierThematique.id.in_([uuid.UUID(x) for x in voulus])))).scalars().all()}
            if set(voulus) - connus:
                raise HTTPException(422, "Dossier introuvable")
        s.jalons_dossiers = voulus
    for champ in ("libelle", "couleur", "actif", "ecriture", "inscriptible", "intervalle_minutes"):
        v = getattr(body, champ)
        if v is not None:
            setattr(s, champ, v.strip() if isinstance(v, str) else v)
    await db.commit()
    return _source_dict(s)


class LectureIcalIn(BaseModel):
    # None ou "" = ne plus relire par un lien iCal (retour à la relecture CalDAV).
    url: str | None = Field(default=None, max_length=2000)


@router.put("/agenda/sources/{sid}/lecture-ical", tags=["Agenda"])
async def regler_lecture_ical(sid: str, body: LectureIcalIn, db: AsyncSession = Depends(get_db),
                              qui=Depends(exiger_utilisateur)) -> dict:
    """
    Relire un agenda CalDAV par son lien iCal (30/11/2026) : pour un serveur qui écrit vite mais met plus d'une
    minute à répondre à une relecture CalDAV (Dolibarr de PRO-MIS). L'ÉCRITURE reste en CalDAV (rendez-vous,
    jalons). Le lien est LU une fois avant d'être enregistré, chiffré, jamais rendu. SORTIE INTERNET : le
    navigateur l'a fait confirmer.
    """
    s = await _la_mienne(db, sid, qui)
    if s.type != "caldav":
        raise HTTPException(422, "Seul un agenda CalDAV se relit par un lien iCal : un abonnement iCal l'est déjà.")
    if not (body.url or "").strip():
        s.url_lecture_chiffree = None
    else:
        try:
            url = synchro.normaliser_url_ics(body.url)
            debut, fin = synchro.fenetre()
            ical.occurrences(await synchro.telecharger_ics(url), debut, fin)
        except ErreurDav as e:
            raise HTTPException(422, str(e)) from e
        except ical.ErreurIcal as e:
            raise HTTPException(422, f"{e} Vérifiez qu'il s'agit bien de l'adresse « au format iCal ».") from e
        s.url_lecture_chiffree = crypto.encrypt(url)
    await db.commit()
    sid_ = s.id
    erreur = await _synchro_immediate(db, s)
    log.info("Lecture iCal d'un agenda CalDAV", source=str(sid_), active=bool(body.url))
    return {**_source_dict(await db.get(AgendaSource, sid_)), "erreur": erreur}


@router.delete("/agenda/sources/{sid}", tags=["Agenda"])
async def retirer_source(sid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Retire l'agenda de la vue : sa copie locale disparaît, RIEN n'est effacé chez le fournisseur."""
    s = await _la_mienne(db, sid, qui)
    await db.execute(delete(AgendaEvenement).where(AgendaEvenement.source_id == s.id))
    # Les jalons publiés restent dans l'agenda chez le fournisseur (rien n'y est effacé) ; s'il est
    # rajouté plus tard, leur nom de ressource fixe les fait réécrire, pas dupliquer.
    await db.execute(delete(AgendaPublication).where(AgendaPublication.source_id == s.id))
    await db.delete(s)
    await db.commit()
    return {"retire": True}


@router.post("/agenda/sources/{sid}/synchroniser", tags=["Agenda"])
async def synchroniser_source(sid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    s = await _la_mienne(db, sid, qui)
    sid_ = s.id
    erreur = await _synchro_immediate(db, s)
    return {"ok": erreur is None, "erreur": erreur, "source": _source_dict(await db.get(AgendaSource, sid_))}


@router.post("/agenda/synchroniser", tags=["Agenda"])
async def synchroniser_tout(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Synchroniser » : relit tout de suite chacun de MES agendas actifs."""
    resultats = []
    for s in await _mes_sources(db, qui):
        if s.actif:
            libelle = s.libelle
            resultats.append({"source": libelle, "erreur": await _synchro_immediate(db, s)})
    return {"resultats": resultats}


def _instant(v: str) -> datetime:
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError as e:
        raise HTTPException(422, f"Date illisible : {v}") from e
    if d.tzinfo is None:
        raise HTTPException(422, "Heure sans fuseau : envoyez un instant ISO 8601 complet.")
    return d.astimezone(timezone.utc)


@router.get("/agenda/evenements", tags=["Agenda"])
async def lister_evenements(debut: str, fin: str, db: AsyncSession = Depends(get_db),
                            qui=Depends(exiger_utilisateur)) -> dict:
    """Les rendez-vous de mes agendas ACTIFS qui chevauchent [debut, fin[ (400 jours au plus), plus les
    anniversaires de mes contacts (calculés, source « anniversaires »)."""
    a, b = _instant(debut), _instant(fin)
    if b <= a or b - a > timedelta(days=400):
        raise HTTPException(422, "Période invalide (400 jours au plus)")
    sortie: list[dict] = []
    sources = {s.id: s for s in await _mes_sources(db, qui) if s.actif}
    if sources:
        rows = (await db.execute(select(AgendaEvenement).where(
            AgendaEvenement.source_id.in_(list(sources)), AgendaEvenement.debut < b,
            (AgendaEvenement.fin > a) | ((AgendaEvenement.fin == AgendaEvenement.debut) & (AgendaEvenement.debut >= a)),
        ).order_by(AgendaEvenement.debut))).scalars().all()
        annuaire = await _annuaire(db, qui)
        liens = await depuis_mail.liens_par_uid(db, qui.id, "rdv", (e.uid for e in rows))
        sortie = [_evenement_dict(e, sources[e.source_id], annuaire, liens.get(e.uid)) for e in rows]
    contacts = (await db.execute(select(ContactCache.id, ContactCache.nom_affiche, ContactCache.anniversaire).where(
        ContactCache.utilisateur_id == qui.id, ContactCache.anniversaire.isnot(None)))).all()
    fetes = anniversaires.occurrences(contacts, a, b)
    return {"evenements": sorted(sortie + fetes, key=lambda e: e["debut"]), "anniversaires": bool(contacts)}


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


@router.get("/agenda/contact/{cid}", tags=["Agenda"])
async def rendez_vous_du_contact(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Les rendez-vous de mes agendas actifs où ce contact figure (organisateur ou invité, par e-mail) :
    les 10 prochains et les 5 derniers, dans la fenêtre synchronisée."""
    try:
        c = await db.get(ContactCache, uuid.UUID(cid))
    except ValueError:
        c = None
    if c is None or c.utilisateur_id != qui.id:
        raise HTTPException(404, "Contact introuvable")
    emails = {str(e).strip().lower() for e in c.emails or [] if e}
    sources = {s.id: s for s in await _mes_sources(db, qui) if s.actif}
    if not emails or not sources:
        return {"a_venir": [], "passes": []}
    # Pré-filtre SQL grossier (le texte JSON contient l'adresse), puis contrôle exact en Python.
    texte = func.lower(cast(AgendaEvenement.participants, Text))
    rows = (await db.execute(select(AgendaEvenement).where(
        AgendaEvenement.source_id.in_(list(sources)), AgendaEvenement.participants.isnot(None),
        or_(*[texte.like(f"%{e}%") for e in emails])).order_by(AgendaEvenement.debut))).scalars().all()
    rows = [e for e in rows if emails & {(p.get("email") or "").lower() for p in e.participants or []}]
    maintenant = _maintenant()
    annuaire = await _annuaire(db, qui)
    def fini(e: AgendaEvenement) -> bool:      # SQLite rend des dates naïves (UTC), PostgreSQL des conscientes
        f = e.fin if e.fin.tzinfo else e.fin.replace(tzinfo=timezone.utc)
        return f < maintenant
    a_venir = [_evenement_dict(e, sources[e.source_id], annuaire) for e in rows if not fini(e)][:10]
    passes = [_evenement_dict(e, sources[e.source_id], annuaire) for e in rows if fini(e)][-5:][::-1]
    return {"a_venir": a_venir, "passes": passes}


def _bornes(body: EvenementIn) -> tuple[date, date] | tuple[datetime, datetime]:
    """Début / fin pour l'iCal : journée entière = dates (fin EXCLUSIVE), sinon instants UTC."""
    if body.journee:
        try:
            d0, d1 = date.fromisoformat(body.debut[:10]), date.fromisoformat(body.fin[:10])
        except ValueError as e:
            raise HTTPException(422, "Dates attendues au format AAAA-MM-JJ") from e
        if d1 < d0:
            raise HTTPException(422, "La fin précède le début")
        return d0, d1 + timedelta(days=1)
    t0, t1 = _instant(body.debut), _instant(body.fin)
    if t1 < t0:
        raise HTTPException(422, "La fin précède le début")
    return t0, t1


_CONFLIT = ("Ce rendez-vous a été modifié ailleurs (téléphone ?) depuis la dernière synchronisation : "
            "synchronisez, puis recommencez.")


def _erreur_http(err: ErreurDav) -> HTTPException:
    if isinstance(err, carnet.ConflitDav):
        return HTTPException(409, _CONFLIT)
    return HTTPException(502, str(err))


def _ou_rien(v: str | None) -> str | None:
    return (v or "").strip() or None


async def _rdv_editable(db: AsyncSession, eid: str, qui, verbe: str) -> tuple[AgendaEvenement, AgendaSource, DavCompte]:
    """Le RDV de l'agenda Matothèque que `qui` peut modifier / supprimer ; sinon l'erreur qui dit où le faire.
    `verbe` : « modifiez-le » / « supprimez-le »."""
    try:
        e = await db.get(AgendaEvenement, uuid.UUID(eid))
    except ValueError:
        e = None
    s = await db.get(AgendaSource, e.source_id) if e else None
    if e is None or s is None or s.utilisateur_id != qui.id:
        raise HTTPException(404, "Rendez-vous introuvable")
    if not (_ouvert(s) and e.href):
        raise HTTPException(409, f"Cet agenda est en lecture seule dans Matothèque : {verbe} chez son fournisseur.")
    if _est_jalon(e):
        raise HTTPException(409, "Jalon d'un dossier : modifiez-le dans le planning du dossier "
                                 "(ou décochez le dossier dans Paramètres › Agendas et contacts).")
    if e.recurrent:
        raise HTTPException(409, f"Rendez-vous répété : {verbe} depuis votre agenda (téléphone ou Synology).")
    compte = await db.get(DavCompte, s.dav_compte_id)
    if compte is None:
        raise HTTPException(409, "Le compte DAV de cet agenda a été retiré.")
    return e, s, compte


@router.post("/agenda/evenements", status_code=201, tags=["Agenda"])
async def creer_evenement(body: EvenementIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Crée le RDV dans l'agenda choisi (`source_id`), sinon dans l'agenda Matothèque — donc sur le Synology
    et sur le téléphone."""
    sources = await _mes_sources(db, qui)
    if body.source_id:
        cible = next((s for s in sources if str(s.id) == body.source_id), None)
        if cible is None:
            raise HTTPException(404, "Agenda introuvable")
        if not _ouvert(cible):
            raise HTTPException(409, f"« {cible.libelle} » est en lecture seule dans Matothèque : ouvrez-le aux "
                                     "rendez-vous dans Paramètres › Agendas, ou choisissez un autre agenda.")
    else:
        cible = next((s for s in sources if s.ecriture and s.type == "caldav"), None)
    if cible is None:
        raise HTTPException(409, "Choisissez d'abord l'agenda où écrire (Paramètres › Agendas : « Agenda Matothèque »).")
    debut, fin = _bornes(body)
    mail = await depuis_mail.mail_a_moi(db, body.mail_id, qui.id)   # vérifié AVANT d'écrire sur le serveur
    compte = await db.get(DavCompte, cible.dav_compte_id)
    if compte is None:
        raise HTTPException(409, f"Le compte DAV de l'agenda « {cible.libelle} » a été retiré.")
    try:
        e = await creation.creer(db, cible, compte, titre=body.titre.strip(), debut=debut, fin=fin,
                                 lieu=_ou_rien(body.lieu), description=_ou_rien(body.description))
    except ErreurDav as err:
        raise HTTPException(502, str(err)) from err
    if mail is not None:
        depuis_mail.lier(db, qui.id, mail, "rdv", e.uid)
    await db.commit()
    log.info("Rendez-vous créé", source=str(cible.id), depuis_mail=mail is not None)
    lien = depuis_mail.lien_du_mail(mail) if mail is not None else None
    return _evenement_dict(e, cible, mail=lien)


@router.put("/agenda/evenements/{eid}", tags=["Agenda"])
async def modifier_evenement(eid: str, body: EvenementIn, db: AsyncSession = Depends(get_db),
                             qui=Depends(exiger_utilisateur)) -> dict:
    """
    Modifie un RDV de l'agenda Matothèque. On repart de la ressource ACTUELLE du serveur (alarmes,
    participants… posés depuis le téléphone sont gardés) et on l'écrit avec l'ETag connu à la dernière
    synchro : si elle a changé ailleurs entre-temps, le serveur refuse (409) au lieu d'écraser.
    """
    e, s, compte = await _rdv_editable(db, eid, qui, "modifiez-le")
    debut, fin = _bornes(body)
    secret = crypto.decrypt(compte.secret_chiffre) if compte.secret_chiffre else None
    try:
        async with carnet.client(compte.identifiant, secret, compte.tls_verifier) as cl:
            actuel, etag_serveur = await carnet.lire(cl, e.href)
            texte = ical.modifier_evenement(actuel, titre=body.titre.strip(), debut=debut, fin=fin,
                                            lieu=_ou_rien(body.lieu), description=_ou_rien(body.description))
            etag = await carnet.ecrire(cl, e.href, texte, e.etag or etag_serveur or "*",
                                       type_contenu="text/calendar; charset=utf-8")
    except ical.ErreurIcal as err:
        raise HTTPException(409, str(err)) from err
    except ErreurDav as err:
        raise _erreur_http(err) from err
    o = ical.occurrences(texte, datetime(1970, 1, 1, tzinfo=timezone.utc), datetime(2200, 1, 1, tzinfo=timezone.utc))[0]
    e.etag, e.titre, e.debut, e.fin, e.journee = etag, o["titre"], o["debut"], o["fin"], o["journee"]
    e.lieu, e.description, e.participants = o["lieu"], o["description"], o["participants"] or None
    await db.commit()
    log.info("Rendez-vous modifié", source=str(s.id))
    return _evenement_dict(e, s, await _annuaire(db, qui))


@router.delete("/agenda/evenements/{eid}", tags=["Agenda"])
async def supprimer_evenement(eid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Supprime un RDV de l'agenda Matothèque (sur le serveur). Les autres agendas sont en lecture seule."""
    e, s, compte = await _rdv_editable(db, eid, qui, "supprimez-le")
    secret = crypto.decrypt(compte.secret_chiffre) if compte.secret_chiffre else None
    try:
        async with carnet.client(compte.identifiant, secret, compte.tls_verifier) as cl:
            await carnet.supprimer(cl, e.href, e.etag)
    except ErreurDav as err:
        raise _erreur_http(err) from err
    await db.execute(delete(AgendaEvenement).where(AgendaEvenement.source_id == s.id, AgendaEvenement.href == e.href))
    await db.commit()
    return {"supprime": True}
