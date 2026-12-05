"""
/api/contacts — la base commune des contacts — plan mails/agenda, D4 (25/11/2026)
=================================================================================
Lit la copie locale (`contacts_cache`) ; ÉCRIT sur le serveur CardDAV d'abord (Synology), puis met la
copie à jour — c'est ce qui fait apparaître une fiche créée ici sur Android (DAVx⁵), et inversement
via la synchro. Chacun ne voit que les contacts de SES comptes DAV (404 sur ceux d'un autre).
Les doublons sont PROPOSÉS ; la fusion est toujours un clic de l'utilisateur.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.contacts import ContactCache
from models.dav import DavCompte
from services.acces import exiger_utilisateur
from services import crypto
from services.contacts import doublons, liens, synchro
from services.dav import carnet, vcard
from services.dav.client import ErreurDav

log = get_logger(__name__)
router = APIRouter()


class ChampsIn(BaseModel):
    nom_affiche: str | None = Field(default=None, max_length=200)
    prenom: str | None = Field(default=None, max_length=100)
    nom: str | None = Field(default=None, max_length=100)
    organisation: str | None = Field(default=None, max_length=200)
    emails: list[str] = Field(default_factory=list, max_length=20)
    telephones: list[str] = Field(default_factory=list, max_length=20)
    adresses: list[str] = Field(default_factory=list, max_length=10)
    anniversaire: str | None = Field(default=None, pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    note: str | None = Field(default=None, max_length=5000)

    def champs(self) -> dict:
        d = self.model_dump()
        d["emails"] = [e.strip() for e in d["emails"] if e and e.strip()]
        d["telephones"] = [t.strip() for t in d["telephones"] if t and t.strip()]
        d["adresses"] = [a.strip() for a in d["adresses"] if a and a.strip()]
        d["anniversaire"] = d["anniversaire"] or None
        d.pop("carnet_url", None)
        if not any([d["nom_affiche"], d["prenom"], d["nom"], d["organisation"], d["emails"], d["telephones"]]):
            raise HTTPException(422, "Donnez au moins un nom, une organisation, un e-mail ou un téléphone.")
        return d


class CreationIn(ChampsIn):
    carnet_url: str = Field(min_length=8, max_length=2000)


class FusionIn(BaseModel):
    garder: str
    retirer: str


def _dict(c: ContactCache) -> dict:
    return {"id": str(c.id), "dav_compte_id": str(c.dav_compte_id), "carnet_url": c.carnet_url,
            "carnet_nom": c.carnet_nom, "nom_affiche": c.nom_affiche, "prenom": c.prenom, "nom": c.nom,
            "organisation": c.organisation, "emails": c.emails or [], "telephones": c.telephones or [],
            "adresses": c.adresses or [], "anniversaire": c.anniversaire, "note": c.note}


async def _mes_comptes(db: AsyncSession, qui) -> list[DavCompte]:
    return list((await db.execute(select(DavCompte).where(DavCompte.utilisateur_id == qui.id)
                                  .order_by(DavCompte.created_at))).scalars().all())


async def _le_mien(db: AsyncSession, cid: str, qui) -> tuple[ContactCache, DavCompte]:
    try:
        c = await db.get(ContactCache, uuid.UUID(cid))
    except ValueError:
        c = None
    if c is None or c.utilisateur_id != qui.id:
        raise HTTPException(404, "Contact introuvable")
    compte = await db.get(DavCompte, c.dav_compte_id)
    if compte is None or compte.utilisateur_id != qui.id:
        raise HTTPException(404, "Contact introuvable")
    return c, compte


def _client(compte: DavCompte):
    secret = crypto.decrypt(compte.secret_chiffre) if compte.secret_chiffre else None
    return carnet.client(compte.identifiant, secret, compte.tls_verifier)


def _erreur(e: ErreurDav) -> HTTPException:
    return HTTPException(409 if isinstance(e, carnet.ConflitDav) else 502, str(e))


@router.get("/contacts", tags=["Contacts"])
async def lister(q: str | None = None, limite: int = 200, decalage: int = 0,
                 db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Les contacts (copie locale), triés par nom ; recherche sur nom, organisation, e-mail, téléphone."""
    limite = max(1, min(limite, 1000))
    req = select(ContactCache).where(ContactCache.utilisateur_id == qui.id)
    if q and q.strip():
        motif = f"%{q.strip().lower()}%"
        chiffres = vcard.normaliser_telephone(q)
        cond = ContactCache.recherche.like(motif)
        if len(chiffres) >= 4:
            cond = cond | ContactCache.recherche.like(f"%{chiffres}%")
        req = req.where(cond)
    total = (await db.execute(select(func.count()).select_from(req.subquery()))).scalar() or 0
    rows = (await db.execute(req.order_by(func.lower(ContactCache.nom_affiche)).offset(max(0, decalage))
                             .limit(limite))).scalars().all()
    comptes = await _mes_comptes(db, qui)
    return {
        "total": total, "contacts": [_dict(c) for c in rows],
        "comptes": [{"id": str(c.id), "libelle": c.libelle,
                     "carnets": [{"url": k["url"], "nom": k.get("nom")} for k in synchro.carnets_de(c)],
                     "synchro_le": c.contacts_synchro_le.isoformat() if c.contacts_synchro_le else None,
                     "erreur": c.contacts_erreur} for c in comptes],
    }


@router.get("/contacts/par-email", tags=["Contacts"])
async def par_email(adresse: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Qui est cet expéditeur ? » — le contact qui porte cet e-mail, ou null (expéditeur inconnu)."""
    a = adresse.strip().lower()
    if "@" not in a:
        return {"contact": None}
    rows = (await db.execute(select(ContactCache).where(
        ContactCache.utilisateur_id == qui.id, ContactCache.recherche.like(f"%{a}%")))).scalars().all()
    trouve = next((c for c in rows if a in [e.lower() for e in c.emails or []]), None)
    return {"contact": _dict(trouve) if trouve else None}


@router.get("/contacts/correspondance", tags=["Contacts"])
async def correspondance(email: str | None = None, telephone: str | None = None, db: AsyncSession = Depends(get_db),
                         qui=Depends(exiger_utilisateur)) -> dict:
    """« Cette personne est-elle dans mes contacts ? » — par e-mail OU téléphone (fin de D4 : la fiche d'un
    intervenant Nounou mène à son contact, ou propose de le créer). Mes contacts seulement."""
    if not liens.cle_email(email) and not liens.cle_telephone(telephone):
        return {"contacts": []}
    rows = (await db.execute(select(ContactCache).where(ContactCache.utilisateur_id == qui.id))).scalars().all()
    trouves = []
    for c in rows:
        r = liens.raisons(liens.cles(c.emails, c.telephones), email, telephone)
        if r:
            trouves.append({**_dict(c), "raisons": r})
    return {"contacts": sorted(trouves, key=lambda x: x["nom_affiche"].lower())}


@router.get("/contacts/{cid}/liens", tags=["Contacts"])
async def liens_du_contact(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Ce qui est relié à une fiche par son e-mail ou son téléphone : intervenants du module Nounou (et leur
    dossier), derniers mails reçus dans MES boîtes. Calculé à chaque lecture, rien n'est stocké."""
    from models.dossier import DossierThematique
    from models.emploi_domicile import Intervenant
    from models.mail import MailCompte, MailMessage
    from services.mail.vues import vue_principale

    c, _compte = await _le_mien(db, cid, qui)
    cle = liens.cles(c.emails, c.telephones)
    intervenants, dossiers = [], {}
    if cle[0] or cle[1]:
        rows = (await db.execute(select(Intervenant, DossierThematique)
                                 .join(DossierThematique, DossierThematique.id == Intervenant.dossier_id)
                                 .where((Intervenant.email.is_not(None)) | (Intervenant.telephone.is_not(None)))
                                 .order_by(Intervenant.created_at))).all()
        for i, d in rows:
            r = liens.raisons(cle, i.email, i.telephone)
            if not r:
                continue
            dossiers.setdefault(d.id, {"slug": d.slug, "titre": d.titre})
            intervenants.append({"id": str(i.id), "nom": i.nom, "prenom": i.prenom, "profil": i.profil,
                                 "statut": i.statut, "raisons": r, "dossier": {"slug": d.slug, "titre": d.titre}})
    mails, nb_mails = [], 0
    if cle[0]:
        boites = select(MailCompte.id).where(MailCompte.utilisateur_id == qui.id)
        filtre = (MailMessage.compte_id.in_(boites), func.lower(MailMessage.expediteur).in_(sorted(cle[0])),
                  vue_principale(MailMessage))
        nb_mails = int((await db.execute(select(func.count()).select_from(MailMessage).where(*filtre))).scalar() or 0)
        for m in (await db.execute(select(MailMessage).where(*filtre)
                                   .order_by(MailMessage.date.desc().nulls_last()).limit(5))).scalars().all():
            mails.append({"id": str(m.id), "objet": m.objet, "date": m.date.isoformat() if m.date else None,
                          "statut": m.statut})
    return {"intervenants": intervenants, "dossiers": list(dossiers.values()), "mails": mails, "nb_mails": nb_mails}


@router.get("/contacts/doublons", tags=["Contacts"])
async def lister_doublons(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Groupes de fiches qui partagent un e-mail ou un téléphone — proposés, jamais fusionnés seuls."""
    rows = (await db.execute(select(ContactCache).where(ContactCache.utilisateur_id == qui.id))).scalars().all()
    par_id = {str(c.id): _dict(c) for c in rows}
    gs = doublons.groupes(list(par_id.values()))
    return {"groupes": [{"raisons": g["raisons"], "contacts": [par_id[i] for i in g["ids"]]} for g in gs]}


@router.post("/contacts/synchroniser", tags=["Contacts"])
async def synchroniser(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Synchroniser maintenant » : relit tout de suite les carnets de chacun de MES comptes DAV."""
    resultats = []
    for c in await _mes_comptes(db, qui):
        if not synchro.carnets_de(c):
            continue
        cid, libelle = c.id, c.libelle
        try:
            resultats.append({"compte": libelle, **await synchro.synchroniser_compte(db, c)})
        except ErreurDav as e:
            await db.rollback()
            c = await db.get(DavCompte, cid)
            c.contacts_erreur, c.contacts_synchro_le = str(e), datetime.now(timezone.utc)
            await db.commit()
            resultats.append({"compte": libelle, "erreur": str(e)})
    return {"resultats": resultats}


@router.post("/contacts", status_code=201, tags=["Contacts"])
async def creer(body: CreationIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Crée la fiche SUR LE SERVEUR (dans le carnet choisi), puis dans la copie locale."""
    champs = body.champs()
    compte = next((c for c in await _mes_comptes(db, qui)
                   if any(k["url"] == body.carnet_url for k in synchro.carnets_de(c))), None)
    if compte is None:
        raise HTTPException(404, "Carnet introuvable dans vos comptes")
    col = next(k for k in synchro.carnets_de(compte) if k["url"] == body.carnet_url)
    texte, uid = vcard.creer(champs)
    href = body.carnet_url.rstrip("/") + "/" + quote(uid) + ".vcf"
    try:
        async with _client(compte) as cl:
            etag = await carnet.ecrire(cl, href, texte, None)
    except ErreurDav as e:
        raise _erreur(e) from e
    c = ContactCache(utilisateur_id=qui.id, dav_compte_id=compte.id, carnet_url=body.carnet_url,
                     carnet_nom=col.get("nom"), href=href)
    synchro.appliquer(c, vcard.lire(texte), vcard_texte=texte, etag=etag, maintenant=datetime.now(timezone.utc))
    db.add(c)
    await db.commit()
    log.info("Contact créé", compte=str(compte.id))
    return _dict(c)


async def _reecrire(c: ContactCache, compte: DavCompte, champs: dict) -> None:
    texte = vcard.modifier(c.vcard, champs)
    try:
        async with _client(compte) as cl:
            etag = await carnet.ecrire(cl, c.href, texte, c.etag or "*")
    except ErreurDav as e:
        raise _erreur(e) from e
    synchro.appliquer(c, vcard.lire(texte), vcard_texte=texte, etag=etag, maintenant=datetime.now(timezone.utc))


@router.patch("/contacts/{cid}", tags=["Contacts"])
async def modifier(cid: str, body: ChampsIn, db: AsyncSession = Depends(get_db),
                   qui=Depends(exiger_utilisateur)) -> dict:
    """Modifie la fiche sur le serveur (refus si elle a changé ailleurs : 409), en gardant photo & co."""
    c, compte = await _le_mien(db, cid, qui)
    await _reecrire(c, compte, body.champs())
    await db.commit()
    return _dict(c)


@router.delete("/contacts/{cid}", tags=["Contacts"])
async def supprimer(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    c, compte = await _le_mien(db, cid, qui)
    try:
        async with _client(compte) as cl:
            await carnet.supprimer(cl, c.href, c.etag)
    except ErreurDav as e:
        raise _erreur(e) from e
    await db.delete(c)
    await db.commit()
    return {"supprime": True}


@router.post("/contacts/fusionner", tags=["Contacts"])
async def fusionner(body: FusionIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Fusion DÉCIDÉE par l'utilisateur : la fiche gardée reçoit ce que l'autre avait en plus ; l'autre
    est supprimée du serveur. Rien n'est perdu (e-mails, téléphones, adresses, notes réunis)."""
    if body.garder == body.retirer:
        raise HTTPException(422, "Choisissez deux fiches différentes.")
    garder, compte_g = await _le_mien(db, body.garder, qui)
    retirer, compte_r = await _le_mien(db, body.retirer, qui)
    await _reecrire(garder, compte_g, doublons.fusionner_champs(_dict(garder), _dict(retirer)))
    await db.commit()
    try:
        async with _client(compte_r) as cl:
            await carnet.supprimer(cl, retirer.href, retirer.etag)
    except ErreurDav as e:
        raise HTTPException(502, f"Fiche complétée, mais l'autre n'a pas pu être supprimée : {e}") from e
    await db.delete(retirer)
    await db.commit()
    return _dict(garder)
