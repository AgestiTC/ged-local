"""
/api/taches — listes de tâches et tâches — plan mails/agenda, D6 (27/11/2026)
=============================================================================
Les listes sont des collections CalDAV à VTODO des comptes DAV de la personne (Synology Calendar) :
le serveur fait foi, Home Assistant et le téléphone y cochent les mêmes tâches. Matothèque en garde
une copie (`taches`) pour afficher et alerter ; chaque écriture part au serveur D'ABORD, avec l'ETag
connu — si la tâche a changé ailleurs entre-temps, le serveur refuse (409) au lieu d'écraser.
Chacun ne voit que SES listes (404 sinon) ; une liste partagée (« Maison ») est ajoutée par chacun
depuis son propre compte.
"""
from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.dav import DavCompte
from models.taches import Tache, TacheListe
from services.acces import exiger_utilisateur
from services import crypto
from services.agenda import ical
from services.dav import carnet
from services.dav.client import ErreurDav
from services.mail import depuis_mail
from services.taches import home_assistant, synchro, vtodo

log = get_logger(__name__)
router = APIRouter()

COULEURS = ("#2563eb", "#16a34a", "#d97706", "#db2777", "#7c3aed", "#0d9488", "#dc2626", "#4b5563")
MOTIF_COULEUR = r"^#[0-9a-fA-F]{6}$"
_ICS = "text/calendar; charset=utf-8"
_CONFLIT = ("Cette tâche a été modifiée ailleurs (téléphone, Home Assistant ?) depuis la dernière "
            "synchronisation : synchronisez, puis recommencez.")


class ListeIn(BaseModel):
    dav_compte_id: str
    url: str = Field(min_length=8, max_length=2000)
    libelle: str | None = Field(default=None, max_length=100)


class ListePatch(BaseModel):
    libelle: str | None = Field(default=None, min_length=1, max_length=100)
    couleur: str | None = Field(default=None, pattern=MOTIF_COULEUR)
    actif: bool | None = None
    defaut: bool | None = None


class TacheIn(BaseModel):
    titre: str = Field(min_length=1, max_length=300)
    liste_id: str | None = None
    # « AAAA-MM-JJ » (échéance d'un jour) ou instant ISO 8601 avec fuseau ; absent = sans échéance.
    echeance: str | None = Field(default=None, max_length=40)
    priorite: int = Field(default=0, ge=0, le=9)
    description: str | None = Field(default=None, max_length=5000)
    # D6c : tâche créée DEPUIS un mail (un de mes mails) — le lien est gardé.
    mail_id: str | None = None


class TachePatch(BaseModel):
    """Seuls les champs ENVOYÉS sont réécrits (`echeance: null` = retirer l'échéance)."""
    titre: str | None = Field(default=None, min_length=1, max_length=300)
    echeance: str | None = Field(default=None, max_length=40)
    priorite: int | None = Field(default=None, ge=0, le=9)
    description: str | None = Field(default=None, max_length=5000)
    fait: bool | None = None


# ─── Utilitaires ──────────────────────────────────────────────────────────────────────

def _liste_dict(li: TacheListe, compte: str | None = None) -> dict:
    return {"id": str(li.id), "libelle": li.libelle, "couleur": li.couleur, "actif": li.actif, "defaut": li.defaut,
            "dav_compte_id": str(li.dav_compte_id), "compte": compte, "url": li.url, "erreur": li.erreur,
            "derniere_synchro": li.derniere_synchro.isoformat() if li.derniere_synchro else None}


def _iso(d: datetime | None) -> str | None:
    if d is None:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat()


def _tache_dict(t: Tache, li: TacheListe, mail: dict | None = None) -> dict:
    return {"id": str(t.id), "liste_id": str(t.liste_id), "liste": li.libelle, "couleur": li.couleur,
            "titre": t.titre, "description": t.description, "echeance": _iso(t.echeance),
            "echeance_journee": t.echeance_journee, "priorite": t.priorite, "statut": t.statut, "fait": t.fait,
            "termine_le": _iso(t.termine_le), "recurrent": t.recurrent, "modifiable": not t.recurrent,
            "mail": mail}   # D6c : le mail d'où vient cette tâche


def _listes_dav(compte: DavCompte) -> list[dict]:
    return [c for c in (compte.collections or [])
            if c.get("type") == "agenda" and c.get("url") and "VTODO" in (c.get("composants") or [])]


async def _mes_listes(db: AsyncSession, qui) -> list[TacheListe]:
    return list((await db.execute(select(TacheListe).where(TacheListe.utilisateur_id == qui.id)
                                  .order_by(TacheListe.created_at))).scalars().all())


async def _la_mienne(db: AsyncSession, lid: str, qui) -> TacheListe:
    try:
        li = await db.get(TacheListe, uuid.UUID(lid))
    except ValueError:
        li = None
    if li is None or li.utilisateur_id != qui.id:
        raise HTTPException(404, "Liste introuvable")
    return li


async def _compte(db: AsyncSession, li: TacheListe) -> DavCompte:
    compte = await db.get(DavCompte, li.dav_compte_id)
    if compte is None:
        raise HTTPException(409, "Le compte DAV de cette liste a été retiré.")
    return compte


def _client(compte: DavCompte):
    secret = crypto.decrypt(compte.secret_chiffre) if compte.secret_chiffre else None
    return carnet.client(compte.identifiant, secret, compte.tls_verifier)


async def _synchro_immediate(db: AsyncSession, li: TacheListe) -> str | None:
    lid = li.id
    try:
        await synchro.synchroniser_liste(db, li)
        return None
    except ErreurDav as e:
        await db.rollback()
        li = await db.get(TacheListe, lid)
        li.erreur, li.derniere_synchro = str(e), datetime.now(timezone.utc)
        await db.commit()
        return str(e)


def lire_echeance(v: str | None) -> date | datetime | None:
    """« AAAA-MM-JJ » → date ; instant ISO avec fuseau → datetime UTC ; vide → None."""
    v = (v or "").strip()
    if not v:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        try:
            return date.fromisoformat(v)
        except ValueError as e:
            raise HTTPException(422, f"Date illisible : {v}") from e
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError as e:
        raise HTTPException(422, f"Date illisible : {v}") from e
    if d.tzinfo is None:
        raise HTTPException(422, "Heure sans fuseau : envoyez un instant ISO 8601 complet.")
    return d.astimezone(timezone.utc)


def _erreur_http(err: ErreurDav) -> HTTPException:
    return HTTPException(409, _CONFLIT) if isinstance(err, carnet.ConflitDav) else HTTPException(502, str(err))


def _appliquer(t: Tache, o: dict, etag: str | None) -> None:
    t.etag, t.titre, t.description, t.echeance = etag, o["titre"], o["description"], o["echeance"]
    t.echeance_journee, t.priorite, t.statut, t.fait = o["echeance_journee"], o["priorite"], o["statut"], o["fait"]
    t.termine_le, t.recurrent = o["termine_le"], o["recurrent"]


# ─── Listes ───────────────────────────────────────────────────────────────────────────

@router.get("/taches/listes", tags=["Tâches"])
async def lister_listes(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Mes listes + les listes de tâches de mes comptes DAV qu'on peut encore ajouter."""
    listes = await _mes_listes(db, qui)
    comptes = (await db.execute(select(DavCompte).where(DavCompte.utilisateur_id == qui.id))).scalars().all()
    par_id = {c.id: c for c in comptes}
    deja = {(li.dav_compte_id, li.url) for li in listes}
    disponibles = [{"dav_compte_id": str(c.id), "compte": c.libelle, "url": a["url"], "nom": a.get("nom")}
                   for c in comptes for a in _listes_dav(c) if (c.id, a["url"]) not in deja]

    def avec_compte(li: TacheListe) -> dict:
        c = par_id.get(li.dav_compte_id)
        # Adresse du serveur + identifiant (pas le mot de passe) : ce que demande l'intégration CalDAV
        # de Home Assistant pour se brancher sur la même liste (guide D6b).
        return {**_liste_dict(li, c.libelle if c else None),
                "url_caldav": (c.url_caldav if c else None), "identifiant": (c.identifiant if c else None)}
    return {"listes": [avec_compte(li) for li in listes], "disponibles": disponibles}


@router.post("/taches/listes", status_code=201, tags=["Tâches"])
async def ajouter_liste(body: ListeIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Une liste de tâches d'un de MES comptes DAV (découverte par « Tester »). La première devient la liste par défaut."""
    try:
        compte = await db.get(DavCompte, uuid.UUID(body.dav_compte_id))
    except ValueError:
        compte = None
    if compte is None or compte.utilisateur_id != qui.id:
        raise HTTPException(404, "Compte introuvable")
    coll = next((a for a in _listes_dav(compte) if a["url"] == body.url), None)
    if coll is None:
        raise HTTPException(404, "Liste de tâches introuvable dans ce compte (cliquez « Tester » sur le compte ?)")
    listes = await _mes_listes(db, qui)
    if any(li.dav_compte_id == compte.id and li.url == body.url for li in listes):
        raise HTTPException(409, "Cette liste est déjà affichée")
    prises = {li.couleur for li in listes}
    li = TacheListe(utilisateur_id=qui.id, dav_compte_id=compte.id, url=body.url,
                    libelle=(body.libelle or coll.get("nom") or "Tâches").strip(),
                    couleur=next((c for c in COULEURS if c not in prises), COULEURS[len(listes) % len(COULEURS)]),
                    defaut=not any(x.defaut for x in listes))
    db.add(li)
    await db.commit()
    lid = li.id
    erreur = await _synchro_immediate(db, li)
    log.info("Liste de tâches ajoutée", liste=str(lid))
    return {**_liste_dict(await db.get(TacheListe, lid), compte.libelle), "erreur": erreur}


@router.patch("/taches/listes/{lid}", tags=["Tâches"])
async def modifier_liste(lid: str, body: ListePatch, db: AsyncSession = Depends(get_db),
                         qui=Depends(exiger_utilisateur)) -> dict:
    li = await _la_mienne(db, lid, qui)
    if body.defaut:
        await db.execute(update(TacheListe).where(TacheListe.utilisateur_id == qui.id, TacheListe.id != li.id)
                         .values(defaut=False))
    for champ in ("libelle", "couleur", "actif", "defaut"):
        v = getattr(body, champ)
        if v is not None:
            setattr(li, champ, v.strip() if isinstance(v, str) else v)
    await db.commit()
    return _liste_dict(li)


@router.delete("/taches/listes/{lid}", tags=["Tâches"])
async def retirer_liste(lid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Retire la liste de Matothèque : sa copie locale disparaît, RIEN n'est effacé sur le serveur."""
    li = await _la_mienne(db, lid, qui)
    await db.execute(delete(Tache).where(Tache.liste_id == li.id))
    await db.delete(li)
    await db.commit()
    return {"retire": True}


@router.post("/taches/listes/{lid}/synchroniser", tags=["Tâches"])
async def synchroniser_liste(lid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Synchronise une seule liste ; l'UI passe par /taches/synchroniser ; gardé pour un client futur."""
    li = await _la_mienne(db, lid, qui)
    lid_ = li.id
    erreur = await _synchro_immediate(db, li)
    return {"ok": erreur is None, "erreur": erreur, "liste": _liste_dict(await db.get(TacheListe, lid_))}


@router.post("/taches/synchroniser", tags=["Tâches"])
async def synchroniser_tout(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    resultats = []
    for li in await _mes_listes(db, qui):
        if li.actif:
            libelle = li.libelle
            resultats.append({"liste": libelle, "erreur": await _synchro_immediate(db, li)})
    return {"resultats": resultats}


# ─── Tâches ───────────────────────────────────────────────────────────────────────────

@router.get("/taches", tags=["Tâches"])
async def lister_taches(liste: str | None = None, db: AsyncSession = Depends(get_db),
                        qui=Depends(exiger_utilisateur)) -> dict:
    """Les tâches de mes listes ACTIVES (à faire, puis terminées depuis moins de 30 jours)."""
    listes = {li.id: li for li in await _mes_listes(db, qui) if li.actif}
    if liste:
        cible = await _la_mienne(db, liste, qui)
        listes = {cible.id: cible} if cible.actif else {}
    if not listes:
        return {"taches": []}
    rows = (await db.execute(select(Tache).where(Tache.liste_id.in_(list(listes))))).scalars().all()
    loin = datetime(9999, 1, 1, tzinfo=timezone.utc)

    def cle(t: Tache):
        e = t.echeance if t.echeance is None or t.echeance.tzinfo else t.echeance.replace(tzinfo=timezone.utc)
        return (t.fait, e or loin, t.priorite or 10, t.titre.lower())
    liens = await depuis_mail.liens_par_uid(db, qui.id, "tache", (t.uid for t in rows))
    return {"taches": [_tache_dict(t, listes[t.liste_id], liens.get(t.uid)) for t in sorted(rows, key=cle)]}


@router.post("/taches", status_code=201, tags=["Tâches"])
async def creer_tache(body: TacheIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Crée la tâche sur le serveur (donc dans Home Assistant et sur le téléphone), puis dans la copie locale."""
    if body.liste_id:
        li = await _la_mienne(db, body.liste_id, qui)
    else:
        li = next((x for x in await _mes_listes(db, qui) if x.defaut), None)
        if li is None:
            raise HTTPException(409, "Ajoutez d'abord une liste de tâches (Paramètres › Agendas et contacts).")
    compte = await _compte(db, li)
    mail = await depuis_mail.mail_a_moi(db, body.mail_id, qui.id)   # vérifié AVANT d'écrire sur le serveur
    texte, uid = vtodo.creer_tache(titre=body.titre.strip(), echeance=lire_echeance(body.echeance),
                                   priorite=body.priorite, description=(body.description or "").strip() or None)
    href = li.url.rstrip("/") + "/" + quote(re.sub(r"[^A-Za-z0-9._-]", "-", uid)) + ".ics"
    try:
        async with _client(compte) as cl:
            etag = await carnet.ecrire(cl, href, texte, None, type_contenu=_ICS)
    except ErreurDav as e:
        raise HTTPException(502, str(e)) from e
    o = vtodo.lire_taches(texte)[0]
    t = Tache(liste_id=li.id, utilisateur_id=qui.id, uid=uid, href=href, titre=o["titre"])
    _appliquer(t, o, etag)
    db.add(t)
    if mail is not None:
        depuis_mail.lier(db, qui.id, mail, "tache", uid)
    await db.commit()
    log.info("Tâche créée", liste=str(li.id), depuis_mail=mail is not None)
    lien = depuis_mail.lien_du_mail(mail) if mail is not None else None
    return _tache_dict(t, li, lien)


async def _tache_modifiable(db: AsyncSession, tid: str, qui) -> tuple[Tache, TacheListe, DavCompte]:
    try:
        t = await db.get(Tache, uuid.UUID(tid))
    except ValueError:
        t = None
    li = await db.get(TacheListe, t.liste_id) if t else None
    if t is None or li is None or li.utilisateur_id != qui.id:
        raise HTTPException(404, "Tâche introuvable")
    if t.recurrent:
        raise HTTPException(409, "Tâche répétée : modifiez-la depuis votre appli de tâches (téléphone ou Synology).")
    return t, li, await _compte(db, li)


@router.patch("/taches/{tid}", tags=["Tâches"])
async def modifier_tache(tid: str, body: TachePatch, db: AsyncSession = Depends(get_db),
                         qui=Depends(exiger_utilisateur)) -> dict:
    """Réécrit SEULEMENT les champs envoyés, en repartant de la tâche ACTUELLE du serveur (alarmes,
    catégories posées ailleurs gardées), avec l'ETag de la dernière synchro (409 si elle a changé)."""
    t, li, compte = await _tache_modifiable(db, tid, qui)
    envoyes = body.model_fields_set
    champs: dict = {}
    if "titre" in envoyes:
        if not (body.titre or "").strip():
            raise HTTPException(422, "Le titre ne peut pas être vide.")
        champs["titre"] = body.titre.strip()
    if "description" in envoyes:
        champs["description"] = (body.description or "").strip() or None
    if "echeance" in envoyes:
        champs["echeance"] = lire_echeance(body.echeance)
    if "priorite" in envoyes:
        champs["priorite"] = body.priorite or 0
    if "fait" in envoyes and body.fait is not None:
        champs["fait"] = body.fait
    if not champs:
        return _tache_dict(t, li)
    try:
        async with _client(compte) as cl:
            actuel, etag_serveur = await carnet.lire(cl, t.href)
            texte = vtodo.modifier_tache(actuel, champs)
            etag = await carnet.ecrire(cl, t.href, texte, t.etag or etag_serveur or "*", type_contenu=_ICS)
    except ical.ErreurIcal as err:
        raise HTTPException(409, str(err)) from err
    except ErreurDav as err:
        raise _erreur_http(err) from err
    _appliquer(t, vtodo.lire_taches(texte)[0], etag)
    await db.commit()
    return _tache_dict(t, li)


@router.delete("/taches/{tid}", tags=["Tâches"])
async def supprimer_tache(tid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Supprime la tâche du serveur (donc de Home Assistant et du téléphone)."""
    t, _li, compte = await _tache_modifiable(db, tid, qui)
    try:
        async with _client(compte) as cl:
            await carnet.supprimer(cl, t.href, t.etag)
    except ErreurDav as err:
        raise _erreur_http(err) from err
    await db.delete(t)
    await db.commit()
    return {"supprime": True}


# ─── Reprise d'une liste Home Assistant (D6b) ─────────────────────────────────────────

class RepriseIn(BaseModel):
    entity_id: str = Field(min_length=6, max_length=200)
    avec_faites: bool = False


@router.get("/taches/home-assistant", tags=["Tâches"])
async def listes_home_assistant(qui=Depends(exiger_utilisateur)) -> dict:
    """Les listes de tâches de Home Assistant (entités `todo.*`), pour la reprise unique."""
    from services import maison_service
    if not maison_service.configure():
        return {"configure": False, "listes": []}
    try:
        return {"configure": True, "listes": await home_assistant.listes()}
    except home_assistant.ErreurHA as e:
        raise HTTPException(502, str(e)) from e


@router.post("/taches/listes/{lid}/reprendre", tags=["Tâches"])
async def reprendre_home_assistant(lid: str, body: RepriseIn, db: AsyncSession = Depends(get_db),
                                   qui=Depends(exiger_utilisateur)) -> dict:
    """
    Recopie les éléments d'une liste Home Assistant dans CETTE liste du Synology. La liste HA est
    seulement LUE. Sans doublon : un élément dont le titre existe déjà dans la liste (à faire ou fait
    récemment, accents et casse ignorés) est sauté — relancer la reprise ne recrée rien.
    Les éléments déjà cochés dans HA ne sont repris que sur demande (`avec_faites`).
    """
    li = await _la_mienne(db, lid, qui)
    compte = await _compte(db, li)
    erreur = await _synchro_immediate(db, li)      # comparer à l'état ACTUEL du serveur
    if erreur:
        raise HTTPException(502, erreur)
    li = await db.get(TacheListe, uuid.UUID(lid))
    try:
        elements = await home_assistant.elements(body.entity_id)
    except home_assistant.ErreurHA as e:
        raise HTTPException(502, str(e)) from e
    connus = {home_assistant.normaliser(t) for t in (await db.execute(
        select(Tache.titre).where(Tache.liste_id == li.id))).scalars().all()}
    repris, doublons, faites_ignorees, echecs = 0, 0, 0, []
    async with _client(compte) as cl:
        for el in elements:
            if el["fait"] and not body.avec_faites:
                faites_ignorees += 1
                continue
            cle = home_assistant.normaliser(el["titre"])
            if cle in connus:
                doublons += 1
                continue
            texte, uid = vtodo.creer_tache(titre=el["titre"], echeance=el["echeance"], description=el["description"])
            if el["fait"]:
                texte = vtodo.modifier_tache(texte, {"fait": True})
            href = li.url.rstrip("/") + "/" + quote(re.sub(r"[^A-Za-z0-9._-]", "-", uid)) + ".ics"
            try:
                await carnet.ecrire(cl, href, texte, None, type_contenu=_ICS)
            except ErreurDav as e:
                echecs.append(f"{el['titre']} : {e}")
                if len(echecs) >= 3:
                    break           # serveur en panne : inutile d'insister sur 200 éléments
                continue
            connus.add(cle)
            repris += 1
    await _synchro_immediate(db, li)
    log.info("Liste Home Assistant reprise", liste=lid, repris=repris, doublons=doublons)
    return {"repris": repris, "doublons": doublons, "faites_ignorees": faites_ignorees, "echecs": echecs}
