"""
Boîtes mail de l'utilisateur connecté — `/api/mail/*` (plan mails, étape 13, 25/11/2026)
=======================================================================================
PERSONNELLES (décision 10 du plan) : 409 sans session, 404 sur la boîte d'un autre, interdites aux
jetons d'automate (`acces.INTERDIT_AUX_JETONS`). « Tester et connecter » : la boîte n'est
enregistrée que si IMAP (et SMTP s'il est rempli) répond. Mot de passe chiffré, jamais rendu.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.mail import MailCompte
from services import crypto
from services.mail import connexion, fournisseurs
from services.mail import oauth_microsoft as msoauth

router = APIRouter()
log = get_logger(__name__)

Chiffrement = Literal["ssl", "starttls"]
HOTE = r"^[A-Za-z0-9.-]+$"


def exiger_utilisateur(request: Request):
    """La personne connectée, ou 409 : une boîte mail est personnelle."""
    qui = getattr(request.state, "utilisateur", None)
    if qui is None:
        raise HTTPException(status_code=409, detail=(
            "Connectez-vous : les boîtes mail sont personnelles (authentification requise)."))
    return qui


class CompteIn(BaseModel):
    fournisseur: str = Field(default="imap", max_length=40)
    libelle: str = Field(min_length=1, max_length=100)
    adresse: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$")
    imap_hote: str = Field(min_length=1, max_length=255, pattern=HOTE)
    imap_port: int = Field(default=993, ge=1, le=65535)
    imap_chiffrement: Chiffrement = "ssl"
    imap_verifier_tls: bool = True
    identifiant: str = Field(min_length=1, max_length=320)
    secret: str = Field(min_length=1, max_length=500)
    smtp_hote: str | None = Field(default=None, max_length=255, pattern=HOTE)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_chiffrement: Chiffrement | None = None
    fenetre_jours: int = Field(default=7, ge=1, le=365)
    etiquette_imap: bool = False


class ComptePatch(BaseModel):
    libelle: str | None = Field(default=None, min_length=1, max_length=100)
    secret: str | None = Field(default=None, max_length=500)    # vide / absent = inchangé
    fenetre_jours: int | None = Field(default=None, ge=1, le=365)
    etiquette_imap: bool | None = None
    # Signature des réponses (R-1) ; une chaîne vide l'efface (retour au nom de la personne).
    signature: str | None = Field(default=None, max_length=2000)


def _dict(c: MailCompte) -> dict:
    return {
        "id": str(c.id), "fournisseur": c.fournisseur, "libelle": c.libelle, "adresse": c.adresse,
        "imap_hote": c.imap_hote, "imap_port": c.imap_port, "imap_chiffrement": c.imap_chiffrement,
        "imap_verifier_tls": c.imap_verifier_tls, "identifiant": c.identifiant,
        "secret_defini": bool(c.secret_chiffre), "smtp_hote": c.smtp_hote, "smtp_port": c.smtp_port,
        "smtp_chiffrement": c.smtp_chiffrement, "fenetre_jours": c.fenetre_jours,
        "etiquette_imap": c.etiquette_imap, "resume": c.resume or {}, "auth": c.auth or "mot_de_passe",
        "signature": c.signature or "",
        "verifie_le": c.verifie_le.isoformat() if c.verifie_le else None, "erreur": c.erreur,
        "derniere_releve": c.derniere_releve.isoformat() if c.derniere_releve else None,
    }


async def _la_mienne(db: AsyncSession, cid: str, qui) -> MailCompte:
    try:
        c = await db.get(MailCompte, uuid.UUID(cid))
    except ValueError:
        c = None
    if c is None or str(c.utilisateur_id) != str(qui.id):
        raise HTTPException(status_code=404, detail="Boîte introuvable")
    return c


def _mdp_application(cle: str) -> bool:
    return bool(fournisseurs.FOURNISSEURS.get(cle, {}).get("mot_de_passe_application"))


@router.get("/mail/fournisseurs", tags=["Mails"])
async def lister_fournisseurs() -> dict:
    return {"fournisseurs": fournisseurs.liste()}


@router.get("/mail/comptes", tags=["Mails"])
async def lister(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    rows = (await db.execute(select(MailCompte).where(MailCompte.utilisateur_id == qui.id)
                             .order_by(MailCompte.created_at))).scalars().all()
    return {"comptes": [_dict(c) for c in rows]}


@router.post("/mail/comptes", status_code=201, tags=["Mails"])
async def tester_et_connecter(body: CompteIn, db: AsyncSession = Depends(get_db),
                              qui=Depends(exiger_utilisateur)) -> dict:
    """Teste IMAP (+ SMTP s'il est rempli) PUIS enregistre ; un échec n'enregistre rien (422 + motif)."""
    if fournisseurs.exige_oauth(body.fournisseur):
        raise HTTPException(status_code=409, detail=(
            "Microsoft (Exchange / Microsoft 365 / Outlook.com) impose une connexion OAuth, pas un mot de "
            "passe : utilisez le bouton « Connecter ma boîte Microsoft 365 »."))
    smtp = (body.smtp_hote, body.smtp_port or 587, body.smtp_chiffrement or "starttls") if body.smtp_hote else None
    try:
        resume = await connexion.tester(
            imap=(body.imap_hote, body.imap_port, body.imap_chiffrement), smtp=smtp,
            verifier=body.imap_verifier_tls, identifiant=body.identifiant, secret=body.secret,
            mdp_application=_mdp_application(body.fournisseur))
    except connexion.ErreurConnexion as e:
        raise HTTPException(status_code=422, detail=str(e))
    c = MailCompte(utilisateur_id=qui.id, fournisseur=body.fournisseur, libelle=body.libelle.strip(),
                   adresse=body.adresse.strip(), imap_hote=body.imap_hote, imap_port=body.imap_port,
                   imap_chiffrement=body.imap_chiffrement, imap_verifier_tls=body.imap_verifier_tls,
                   identifiant=body.identifiant.strip(), secret_chiffre=crypto.encrypt(body.secret),
                   smtp_hote=body.smtp_hote, smtp_port=smtp[1] if smtp else None,
                   smtp_chiffrement=smtp[2] if smtp else None, fenetre_jours=body.fenetre_jours,
                   etiquette_imap=body.etiquette_imap, resume=resume,
                   verifie_le=datetime.now(timezone.utc))
    db.add(c)
    await db.commit()
    await db.refresh(c)
    log.info("Boîte mail connectée", compte=str(c.id), fournisseur=c.fournisseur)   # jamais l'adresse ni le secret
    return _dict(c)


@router.post("/mail/comptes/{cid}/tester", tags=["Mails"])
async def tester(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Re-teste une boîte enregistrée. Un échec est une RÉPONSE (ok=false + motif), pas une erreur HTTP."""
    c = await _la_mienne(db, cid, qui)
    smtp = (c.smtp_hote, c.smtp_port, c.smtp_chiffrement) if c.smtp_hote else None
    erreur = None
    try:
        secret = crypto.decrypt(c.secret_chiffre or "") or ""
        if c.auth == "oauth_microsoft":
            # Jeton d'accès frais à chaque test ; Microsoft fait tourner le jeton de rafraîchissement.
            jetons = await msoauth.rafraichir(msoauth.reglages(), crypto.decrypt(c.oauth_refresh_chiffre or ""))
            c.oauth_refresh_chiffre = crypto.encrypt(jetons["refresh_token"])
            secret = "oauth:" + jetons["access_token"]
        c.resume = await connexion.tester(
            imap=(c.imap_hote, c.imap_port, c.imap_chiffrement), smtp=smtp, verifier=c.imap_verifier_tls,
            identifiant=c.identifiant, secret=secret, mdp_application=_mdp_application(c.fournisseur))
    except (connexion.ErreurConnexion, msoauth.ErreurOAuth) as e:
        erreur = str(e)
    c.erreur = erreur
    c.verifie_le = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(c)
    return {"ok": erreur is None, "erreur": erreur, "compte": _dict(c)}


@router.patch("/mail/comptes/{cid}", tags=["Mails"])
async def modifier(cid: str, body: ComptePatch, db: AsyncSession = Depends(get_db),
                   qui=Depends(exiger_utilisateur)) -> dict:
    c = await _la_mienne(db, cid, qui)
    champs = body.model_dump(exclude_unset=True)
    secret = champs.pop("secret", None)
    if secret:
        c.secret_chiffre = crypto.encrypt(secret)
    for k, v in champs.items():
        if v is not None:
            setattr(c, k, v)
    await db.commit()
    await db.refresh(c)
    return _dict(c)


@router.delete("/mail/comptes/{cid}", tags=["Mails"])
async def supprimer(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    c = await _la_mienne(db, cid, qui)
    await db.delete(c)
    await db.commit()
    return {"ok": True}


# ─── OAuth Microsoft (étape 13 bis) : chaque utilisateur connecte SA boîte ────────────────────

@router.get("/mail/oauth/microsoft/demarrer", tags=["Mails"])
async def microsoft_demarrer(qui=Depends(exiger_utilisateur)) -> dict:
    """L'adresse de connexion Microsoft, liée à la session par un `state` signé (10 min)."""
    r = msoauth.reglages()
    if not msoauth.configure(r):
        raise HTTPException(status_code=409, detail=(
            "L'application Microsoft n'est pas encore déclarée : l'administrateur doit renseigner l'ID client, "
            "l'annuaire et le secret (Paramètres › Boîtes mail › Application Microsoft), avec une adresse HTTPS."))
    return {"url": msoauth.url_autorisation(r, msoauth.state_emettre(str(qui.id)))}


def _retour(erreur: str | None = None) -> RedirectResponse:
    """Retour de Microsoft sur « Mes boîtes » (`/mails/boites`), ouvert à tous — pas sur Paramètres, réservé aux
    administrateurs : la boîte est celle de la personne qui se connecte (29/11/2026)."""
    from urllib.parse import quote
    cible = "/mails/boites?mail=ok" if erreur is None else f"/mails/boites?mail_erreur={quote(erreur[:300])}"
    return RedirectResponse(cible, status_code=302)


def utilisateur_ou_rien(request: Request):
    """La personne connectée, ou None : le retour de Microsoft REDIRIGE toujours, il ne lève pas."""
    return getattr(request.state, "utilisateur", None)


@router.get("/mail/oauth/microsoft/callback", tags=["Mails"])
async def microsoft_retour(code: str | None = None, state: str | None = None,
                           error_description: str | None = None, db: AsyncSession = Depends(get_db),
                           qui=Depends(utilisateur_ou_rien)):
    """Retour de Microsoft : vérifie le `state`, échange le code, teste IMAP/SMTP en XOAUTH2, enregistre
    la boîte (ou la met à jour) — jeton de rafraîchissement CHIFFRÉ, aucun mot de passe. Toujours une
    redirection vers Paramètres, avec le résultat en clair."""
    if qui is None:
        return _retour("Session expirée : reconnectez-vous à Matothèque, puis recommencez.")
    if error_description or not code or not state:
        return _retour(f"Connexion Microsoft annulée ou refusée : {(error_description or 'aucun code reçu').splitlines()[0]}")
    r = msoauth.reglages()
    try:
        msoauth.state_verifier(state, str(qui.id))
        jetons = await msoauth.echanger_code(r, code)
        resume = await connexion.tester(imap=msoauth.IMAP, smtp=msoauth.SMTP, verifier=True,
                                        identifiant=jetons["adresse"], secret="oauth:" + jetons["access_token"])
    except (msoauth.ErreurOAuth, connexion.ErreurConnexion) as e:
        log.warning("Connexion Microsoft échouée", motif=str(e))
        return _retour(str(e))
    existante = (await db.execute(select(MailCompte).where(
        MailCompte.utilisateur_id == qui.id, MailCompte.adresse == jetons["adresse"],
        MailCompte.auth == "oauth_microsoft"))).scalar_one_or_none()
    c = existante or MailCompte(utilisateur_id=qui.id, fournisseur="microsoft365", libelle=jetons["adresse"],
                                adresse=jetons["adresse"], imap_hote=msoauth.IMAP[0], imap_port=msoauth.IMAP[1],
                                imap_chiffrement=msoauth.IMAP[2], identifiant=jetons["adresse"],
                                smtp_hote=msoauth.SMTP[0], smtp_port=msoauth.SMTP[1], smtp_chiffrement=msoauth.SMTP[2],
                                auth="oauth_microsoft")
    c.oauth_refresh_chiffre = crypto.encrypt(jetons["refresh_token"])
    c.resume, c.erreur, c.verifie_le = resume, None, datetime.now(timezone.utc)
    if existante is None:
        db.add(c)
    await db.commit()
    log.info("Boîte Microsoft connectée (OAuth)", compte=str(c.id))
    return _retour()


# ─── Relève (étape 14) ─────────────────────────────────────────────────────────────────

@router.post("/mail/comptes/{cid}/relever", tags=["Mails"])
async def relever_maintenant(cid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Relever maintenant » : met une relève en file (le worker la fait), jamais deux à la fois."""
    from sqlalchemy import text as _text
    from services import job_worker
    c = await _la_mienne(db, cid, qui)
    deja = (await db.execute(_text(
        "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = 'mail_releve' "
        "AND parametres->>'compte_id' = :cid LIMIT 1"), {"cid": str(c.id)})).scalar()
    if deja:
        return {"en_file": True, "deja": True}
    job_id = await job_worker.enqueue(db, "mail_releve", {"compte_id": str(c.id), "cible": c.libelle})
    await db.commit()
    return {"en_file": True, "job_id": job_id}


STATUTS = ("a_traiter", "a_repondre", "traite")


def vue_principale(MailMessage):
    """La vue principale de « Mes mails » : la réception SANS les indésirables (M2), plus les mails du
    dossier Spam que l'utilisateur (ou l'IA) a jugés sains — un faux positif du fournisseur s'y retrouve."""
    from sqlalchemy import and_, or_
    return or_(and_(MailMessage.dossier == "INBOX", MailMessage.indesirable.is_not(True)),
               and_(MailMessage.dossier == "Spam", MailMessage.indesirable.is_(False)))


def vue_indesirables(MailMessage):
    """La tuile « Indésirables » (M2) : tout mail jugé indésirable, et le dossier Spam pas encore jugé."""
    from sqlalchemy import and_, or_
    return or_(MailMessage.indesirable.is_(True),
               and_(MailMessage.dossier == "Spam", MailMessage.indesirable.is_(None)))


def statut_effectif(MailMessage):
    """Le statut affiché (M4) : celui posé à la main, sinon celui PROPOSÉ par une règle ou l'IA locale."""
    from sqlalchemy import func as _func
    return _func.coalesce(MailMessage.statut, MailMessage.statut_propose)


def sans_lettres_info(MailMessage):
    """Vue principale SANS les lettres d'info (M6, au choix de la personne) : une catégorie vide reste visible."""
    from sqlalchemy import or_
    return or_(MailMessage.categorie.is_(None), MailMessage.categorie != "lettres_info")


def _filtre_messages(q, MailMessage, statut: str | None, non_lus: bool, recherche: str | None,
                     indesirables: bool = False, categorie: str | None = None, sans_lettres: bool = False):
    """Filtres de la liste « Mes mails » : statut affiché (posé, sinon proposé — M4), « sans », « proposes »
    (proposé et pas encore confirmé), non lus, texte (objet / expéditeur), catégorie (M6 ; « sans » = pas
    encore triée). La vue principale (réception sans les indésirables, et sans les lettres d'info si la
    personne les masque — sauf quand elle les demande par leur catégorie), ou seulement les indésirables (M2)."""
    q = q.where(vue_indesirables(MailMessage) if indesirables else vue_principale(MailMessage))
    if categorie == "sans":
        q = q.where(MailMessage.categorie.is_(None))
    elif categorie:
        q = q.where(MailMessage.categorie == categorie)
    elif sans_lettres and not indesirables:
        q = q.where(sans_lettres_info(MailMessage))
    if statut == "sans":
        q = q.where(statut_effectif(MailMessage).is_(None))
    elif statut == "proposes":
        q = q.where(MailMessage.statut.is_(None), MailMessage.statut_propose.is_not(None))
    elif statut in STATUTS:
        q = q.where(statut_effectif(MailMessage) == statut)
    if non_lus:
        q = q.where(MailMessage.lu.is_(False))
    if recherche and recherche.strip():
        motif = f"%{recherche.strip()}%"
        q = q.where(MailMessage.objet.ilike(motif) | MailMessage.expediteur.ilike(motif)
                    | MailMessage.expediteur_nom.ilike(motif))
    return q


async def _noms(db: AsyncSession, ids: set) -> dict:
    from models.auth import Utilisateur
    ids = {i for i in ids if i}
    if not ids:
        return {}
    rows = (await db.execute(select(Utilisateur.id, Utilisateur.nom, Utilisateur.identifiant)
                             .where(Utilisateur.id.in_(ids)))).all()
    return {i: (nom or ident or "?") for i, nom, ident in rows}


def _message_dict(m, noms: dict) -> dict:
    return {
        "id": str(m.id), "compte_id": str(m.compte_id), "expediteur": m.expediteur, "expediteur_nom": m.expediteur_nom,
        "destinataires": m.destinataires, "objet": m.objet, "date": m.date.isoformat() if m.date else None,
        "lu": m.lu, "a_pj": m.a_pj, "taille": m.taille, "statut": m.statut,
        # Nombre de vraies pièces jointes (M1, BODYSTRUCTURE) ; None = mail relevé avant M1 (icône seule).
        "nb_pj": len(m.pieces) if isinstance(m.pieces, list) else None,
        "statut_par": noms.get(m.statut_par) if m.statut_par else None,
        "statut_le": m.statut_le.isoformat() if m.statut_le else None,
        # Tri (M3+) : catégorie de la liste fermée, et pourquoi (affiché au survol).
        "categorie": m.categorie, "tri_raison": m.tri_raison, "categorie_par": m.categorie_par,
        # Statut PROPOSÉ (M4) par une règle ou l'IA, distinct du statut posé à la main.
        "statut_propose": m.statut_propose,
        "desinscription": bool(m.abonnement),
        # Indésirables (M2) : verdict, qui l'a rendu, pourquoi ; et le dossier (réception ou Spam du fournisseur).
        "dossier": m.dossier, "indesirable": m.indesirable, "indesirable_par": m.indesirable_par,
        "indesirable_raison": m.indesirable_raison}


@router.get("/mail/messages", tags=["Mails"])
async def lister_messages(compte_id: str | None = None, statut: str | None = None, non_lus: bool = False,
                          q: str | None = None, limite: int = 100, decalage: int = 0, indesirables: bool = False,
                          categorie: str | None = None, sans_lettres: bool = False,
                          db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Les en-têtes relevés des boîtes de l'utilisateur (les plus récents d'abord), filtrables."""
    from sqlalchemy import func as _func
    from models.mail import MailMessage
    from services.mail import tri as _tri
    if categorie and categorie != "sans" and categorie not in _tri.CATEGORIES:
        raise HTTPException(422, "Catégorie inconnue")
    limite = max(1, min(limite, 500))
    mes = select(MailCompte.id).where(MailCompte.utilisateur_id == qui.id)
    req = select(MailMessage).where(MailMessage.compte_id.in_(mes))
    if compte_id:
        req = req.where(MailMessage.compte_id == (await _la_mienne(db, compte_id, qui)).id)
    req = _filtre_messages(req, MailMessage, statut, non_lus, q, indesirables, categorie, sans_lettres)
    total = (await db.execute(select(_func.count()).select_from(req.subquery()))).scalar() or 0
    rows = (await db.execute(req.order_by(MailMessage.date.desc().nullslast(), MailMessage.uid.desc())
                             .offset(max(0, decalage)).limit(limite))).scalars().all()
    noms = await _noms(db, {m.statut_par for m in rows})
    # D5c / D6c : les RDV et tâches déjà créés depuis ces mails (puce dans la liste).
    from services.mail import depuis_mail
    liens = await depuis_mail.liens_par_mail(db, [m.id for m in rows])
    return {"total": total, "messages": [{**_message_dict(m, noms), "liens": liens.get(str(m.id), [])} for m in rows]}


def prioritaire_non_traite(MailMessage):
    """D9 : un mail de la catégorie « Prioritaire » dont le statut affiché (posé, sinon proposé) n'est pas « traité »."""
    effectif = statut_effectif(MailMessage)
    return (MailMessage.categorie == "prioritaire") & (effectif.is_(None) | (effectif != "traite"))


async def compteurs_entete(db: AsyncSession, utilisateur_id, sans_lettres: bool = False) -> dict:
    """Le ✉ de l'en-tête (D9), servi avec la cloche : mes boîtes, mes non-lus, mes prioritaires non traités.

    Deux requêtes légères, pour ne pas ajouter d'interrogation à l'en-tête : la cloche est déjà relue
    chaque minute. Mêmes règles que les tuiles de « Mes mails » (vue principale, lettres d'info au choix)."""
    from sqlalchemy import case, func as _func
    from models.mail import MailMessage
    mes = select(MailCompte.id).where(MailCompte.utilisateur_id == utilisateur_id)
    boites = int((await db.execute(select(_func.count()).select_from(mes.subquery()))).scalar() or 0)
    if not boites:
        return {"boites": 0, "non_lus": 0, "prioritaires": 0}
    vue = vue_principale(MailMessage)
    if sans_lettres:
        vue = vue & sans_lettres_info(MailMessage)
    non_lus, prioritaires = (await db.execute(select(
        _func.sum(case((MailMessage.lu.is_(False), 1), else_=0)),
        _func.sum(case((prioritaire_non_traite(MailMessage), 1), else_=0)),
    ).where(MailMessage.compte_id.in_(mes), vue))).one()
    return {"boites": boites, "non_lus": int(non_lus or 0), "prioritaires": int(prioritaires or 0)}


@router.get("/mail/tableau", tags=["Mails"])
async def tableau(compte_id: str | None = None, sans_lettres: bool = False, db: AsyncSession = Depends(get_db),
                  qui=Depends(exiger_utilisateur)) -> dict:
    """En-tête de « Mes mails » : les boîtes (état de la relève) et les compteurs des tuiles."""
    from sqlalchemy import case, func as _func
    from models.mail import MailMessage
    boites = (await db.execute(select(MailCompte).where(MailCompte.utilisateur_id == qui.id)
                               .order_by(MailCompte.created_at))).scalars().all()
    ids = [c.id for c in boites]
    if compte_id:
        ids = [(await _la_mienne(db, compte_id, qui)).id]
    # « À traiter » / « À répondre » comptent le statut affiché (posé, sinon proposé — M4) ; « Proposés »
    # = proposés et pas encore confirmés ; « a_trier » = mails que l'IA locale n'a pas encore vus.
    # M6 : les tuiles suivent la vue affichée (lettres d'info masquées ou non) ; les puces de catégories
    # comptent toute la vue principale, pour qu'une catégorie masquée reste atteignable.
    compteurs = {"total": 0, "non_lus": 0, "a_traiter": 0, "a_repondre": 0, "traites": 0, "proposes": 0,
                 "prioritaires": 0}
    categories: dict[str, int] = {}
    if ids:
        from services.mail import tri as _tri
        effectif = statut_effectif(MailMessage)
        vue = vue_principale(MailMessage)
        if sans_lettres:
            vue = vue & sans_lettres_info(MailMessage)
        r = (await db.execute(select(
            _func.count(),
            _func.sum(case((MailMessage.lu.is_(False), 1), else_=0)),
            _func.sum(case((effectif == "a_traiter", 1), else_=0)),
            _func.sum(case((effectif == "a_repondre", 1), else_=0)),
            _func.sum(case((MailMessage.statut == "traite", 1), else_=0)),
            _func.sum(case(((MailMessage.statut.is_(None)) & (MailMessage.statut_propose.is_not(None)), 1), else_=0)),
            _func.sum(case((MailMessage.categorie == "prioritaire", 1), else_=0)),
        ).where(MailMessage.compte_id.in_(ids), vue))).one()
        compteurs = dict(zip(compteurs, (int(x or 0) for x in r)))
        # Puces de catégories (M6) : « sans » = pas encore triés.
        for cat, n in (await db.execute(select(MailMessage.categorie, _func.count()).where(
                MailMessage.compte_id.in_(ids), vue_principale(MailMessage)).group_by(MailMessage.categorie))).all():
            categories[cat or "sans"] = int(n)
        # Le dossier Spam du fournisseur, relevé en lecture (M1b) : compté à part, hors de la vue.
        compteurs["spam"] = int((await db.execute(select(_func.count()).where(
            MailMessage.compte_id.in_(ids), MailMessage.dossier == "Spam"))).scalar() or 0)
        # Les lettres d'info de la réception (M3) : la tuile « Abonnements » (indésirables à part).
        compteurs["lettres_info"] = int((await db.execute(select(_func.count()).where(
            MailMessage.compte_id.in_(ids), MailMessage.dossier == "INBOX", MailMessage.indesirable.is_not(True),
            MailMessage.categorie == "lettres_info"))).scalar() or 0)
        # Indésirables (M2) : la tuile pour les revoir, et les douteux que l'IA locale n'a pas encore tranchés.
        compteurs["indesirables"] = int((await db.execute(select(_func.count()).where(
            MailMessage.compte_id.in_(ids), vue_indesirables(MailMessage)))).scalar() or 0)
        compteurs["douteux"] = int((await db.execute(select(_func.count()).where(
            MailMessage.compte_id.in_(ids), MailMessage.indesirable_par == "douteux"))).scalar() or 0)
        compteurs["a_trier"] = int((await db.execute(select(_func.count()).where(
            MailMessage.compte_id.in_(ids), _tri.a_trier(MailMessage)))).scalar() or 0)
        # Pièces jointes à ranger (M5) : celles des mails de la vue, pas encore rangées ni ignorées.
        from models.mail import MailPiece
        from services.mail import pieces as _pieces
        compteurs["pj_a_ranger"] = int((await db.execute(select(_func.count()).select_from(MailPiece).join(
            MailMessage, _pieces.vue_pieces(MailMessage, MailPiece)).where(
            MailPiece.compte_id.in_(ids), MailPiece.statut.in_(("a_proposer", "a_ranger", "en_cours"))))).scalar() or 0)
    return {
        "boites": [{"id": str(c.id), "libelle": c.libelle, "adresse": c.adresse, "fournisseur": c.fournisseur,
                    "fenetre_jours": c.fenetre_jours, "erreur": c.erreur,
                    "derniere_releve": c.derniere_releve.isoformat() if c.derniere_releve else None}
                   for c in boites],
        "compteurs": compteurs,
        "categories": categories,
        "fenetre_jours": max((c.fenetre_jours for c in boites), default=7),
    }


async def _message_a_moi(db: AsyncSession, mid: str, qui):
    """Le message et sa boîte — 404 s'il n'est pas dans une boîte de l'utilisateur."""
    import uuid as _uuid
    from models.mail import MailMessage
    try:
        m = await db.get(MailMessage, _uuid.UUID(mid))
    except ValueError:
        m = None
    c = await db.get(MailCompte, m.compte_id) if m else None
    if m is None or c is None or c.utilisateur_id != qui.id:
        raise HTTPException(404, "Mail introuvable")
    return m, c


class LotIn(BaseModel):
    ids: list[str]
    statut: str | None = None


@router.post("/mail/messages/marquer-lus", tags=["Mails"])
async def marquer_lus(body: LotIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Marquer la liste lue » : drapeau Seen posé sur chaque boîte concernée, puis dans le cache."""
    from services.mail import lecture
    from services.mail import oauth_microsoft as msoauth
    par_boite: dict = {}
    for mid in body.ids[:500]:
        m, c = await _message_a_moi(db, mid, qui)
        par_boite.setdefault(c.id, (c, []))[1].append(m)
    marques, erreurs = 0, []
    for c, messages in par_boite.values():
        try:
            marques += await lecture.marquer_lus(db, c, messages)
        except (lecture.ErreurLecture, connexion.ErreurConnexion, msoauth.ErreurOAuth) as e:
            erreurs.append(f"{c.libelle} : {e}")
    await db.commit()
    return {"marques": marques, "erreurs": erreurs}


@router.post("/mail/messages/statut", tags=["Mails"])
async def statut_lot(body: LotIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """« Marquer la liste traitée » (ou tout autre statut) pour plusieurs mails d'un coup."""
    from datetime import datetime, timezone
    if body.statut is not None and body.statut not in STATUTS:
        raise HTTPException(422, "Statut inconnu")
    maintenant = datetime.now(timezone.utc)
    n = 0
    for mid in body.ids[:500]:
        m, _c = await _message_a_moi(db, mid, qui)
        m.statut = body.statut
        m.statut_par = qui.id if body.statut else None
        m.statut_le = maintenant if body.statut else None
        n += 1
    await db.commit()
    return {"modifies": n}


@router.get("/mail/messages/{mid}", tags=["Mails"])
async def lire_message(mid: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Lecture sécurisée (étape 15) : corps relu sur la boîte, HTML isolé, pièces jointes listées."""
    from services.mail import lecture
    from services.mail import oauth_microsoft as msoauth
    m, c = await _message_a_moi(db, mid, qui)
    try:
        contenu = await lecture.lire(db, c, m)
    except (lecture.ErreurLecture, connexion.ErreurConnexion, msoauth.ErreurOAuth) as e:
        raise HTTPException(502, str(e)) from e
    await db.commit()
    noms = await _noms(db, {m.statut_par})
    return {**_message_dict(m, noms), "contenu": contenu, "boite": {"libelle": c.libelle, "adresse": c.adresse}}


class StatutIn(BaseModel):
    statut: str | None = None


@router.patch("/mail/messages/{mid}", tags=["Mails"])
async def poser_statut(mid: str, body: StatutIn, db: AsyncSession = Depends(get_db),
                       qui=Depends(exiger_utilisateur)) -> dict:
    """À traiter / à répondre / traité (ou rien) — retient qui l'a posé et quand.
    Un statut qui CONTREDIT le tri proposé (M4) est une correction : le tri est figé et l'exemple gardé
    pour l'IA. Retirer le statut d'un mail qui avait une proposition = « rien à faire »."""
    from datetime import datetime, timezone
    from services.mail import tri
    if body.statut is not None and body.statut not in STATUTS:
        raise HTTPException(422, "Statut inconnu")
    m, _c = await _message_a_moi(db, mid, qui)
    if tri.est_correction_statut(m, body.statut):
        await tri.corriger(db, qui.id, m, categorie=None, statut=body.statut)
    m.statut = body.statut
    m.statut_par = qui.id if body.statut else None
    m.statut_le = datetime.now(timezone.utc) if body.statut else None
    await db.commit()
    return _message_dict(m, await _noms(db, {m.statut_par}))


class CategorieIn(BaseModel):
    categorie: str


@router.patch("/mail/messages/{mid}/categorie", tags=["Mails"])
async def poser_categorie(mid: str, body: CategorieIn, db: AsyncSession = Depends(get_db),
                          qui=Depends(exiger_utilisateur)) -> dict:
    """Changer la catégorie d'un mail (liste fermée D-10, M4) : le tri est figé (ni règle ni IA ne le
    réécrivent) et la correction devient un exemple pour l'IA locale. Rien n'est écrit dans la boîte."""
    from services.mail import tri
    if body.categorie not in tri.CATEGORIES:
        raise HTTPException(422, "Catégorie inconnue")
    m, _c = await _message_a_moi(db, mid, qui)
    await tri.corriger(db, qui.id, m, categorie=body.categorie, statut=m.statut)
    await db.commit()
    return _message_dict(m, await _noms(db, {m.statut_par}))


@router.post("/mail/relever-tout", tags=["Mails"])
async def relever_tout(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Bouton 🔄 de l'en-tête : une relève pour CHAQUE boîte de l'utilisateur (sauf celles déjà en cours)."""
    from sqlalchemy import text as _text
    from services import job_worker
    boites = (await db.execute(select(MailCompte).where(MailCompte.utilisateur_id == qui.id))).scalars().all()
    lancees = 0
    for c in boites:
        deja = (await db.execute(_text(
            "SELECT 1 FROM jobs WHERE statut IN ('pending','running') AND type = 'mail_releve' "
            "AND parametres->>'compte_id' = :cid LIMIT 1"), {"cid": str(c.id)})).scalar()
        if not deja:
            await job_worker.enqueue(db, "mail_releve", {"compte_id": str(c.id), "cible": c.libelle})
            lancees += 1
    await db.commit()
    return {"boites": len(boites), "lancees": lancees}


# ─── Abonnements (plan mails-tri-pj, M3) ──────────────────────────────────────────────

ABONNEMENTS_IDS_MAX = 200


@router.get("/mail/abonnements", tags=["Mails"])
async def lister_abonnements(compte_id: str | None = None, db: AsyncSession = Depends(get_db),
                             qui=Depends(exiger_utilisateur)) -> dict:
    """« Mes abonnements » : les lettres d'info de la réception, un expéditeur par ligne (par boîte)."""
    from models.mail import MailMessage
    mes = select(MailCompte.id).where(MailCompte.utilisateur_id == qui.id)
    req = select(MailMessage).where(MailMessage.compte_id.in_(mes), MailMessage.dossier == "INBOX",
                                    MailMessage.indesirable.is_not(True), MailMessage.categorie == "lettres_info")
    if compte_id:
        req = req.where(MailMessage.compte_id == (await _la_mienne(db, compte_id, qui)).id)
    rows = (await db.execute(req.order_by(MailMessage.date.desc().nullslast()))).scalars().all()
    groupes: dict = {}
    for m in rows:
        cle = (str(m.compte_id), (m.expediteur or "").lower())
        g = groupes.get(cle)
        if g is None:
            g = groupes[cle] = {"compte_id": cle[0], "expediteur": m.expediteur, "expediteur_nom": m.expediteur_nom,
                                "nb": 0, "non_lus": 0, "dernier": m.date.isoformat() if m.date else None,
                                "dernier_objet": m.objet, "desinscription": None, "message_id": None, "ids": []}
        g["nb"] += 1
        g["non_lus"] += 0 if m.lu else 1
        if len(g["ids"]) < ABONNEMENTS_IDS_MAX:
            g["ids"].append(str(m.id))
        if g["desinscription"] is None and m.abonnement:
            g["desinscription"] = {"un_clic": bool(m.abonnement.get("un_clic")),
                                   "lien": bool(m.abonnement.get("url")), "mailto": bool(m.abonnement.get("mailto"))}
            g["message_id"] = str(m.id)
    liste = sorted(groupes.values(), key=lambda g: (-g["nb"], g["expediteur"] or ""))
    return {"abonnements": liste, "total": len(liste)}


class DesinscrireIn(BaseModel):
    message_id: str
    # La désinscription est une SORTIE INTERNET : jamais sans un accord explicite (décision T-2).
    confirme: bool = False


@router.post("/mail/abonnements/desinscrire", tags=["Mails"])
async def desinscrire(body: DesinscrireIn, db: AsyncSession = Depends(get_db),
                      qui=Depends(exiger_utilisateur)) -> dict:
    """
    « Se désinscrire » d'une lettre d'info (T-2). Désinscription en un clic (RFC 8058) : le SERVEUR
    poste `List-Unsubscribe=One-Click` sur l'URL https de l'expéditeur — après l'accord, une adresse
    PUBLIQUE vérifiée (jamais le réseau local, redirections comprises) et une ligne au journal écrite
    AVANT l'envoi. Sinon : le lien (ou le mailto) est rendu pour que le navigateur de l'utilisateur
    l'ouvre — le serveur ne visite pas une page de désinscription à sa place.
    """
    import httpx

    from services import audit
    from services.destination_publique import DestinationInterdite, crochet_requete, verifier_url

    if not body.confirme:
        raise HTTPException(status_code=400, detail="La désinscription demande votre accord explicite.")
    m, _c = await _message_a_moi(db, body.message_id, qui)
    a = m.abonnement or {}
    if not a:
        raise HTTPException(status_code=404, detail="Ce mail ne donne aucun moyen de se désinscrire.")
    if not a.get("un_clic"):
        return {"mode": "lien" if a.get("url") else "mailto", "url": a.get("url"), "mailto": a.get("mailto")}
    url = a["url"]
    try:
        await verifier_url(url)
    except DestinationInterdite as e:
        raise HTTPException(status_code=400, detail=f"Lien de désinscription refusé : {e}")
    await audit.emit_strict("mail_desinscription", "info", cible=m.expediteur,
                            message="Désinscription en un clic (RFC 8058) confirmée par l'utilisateur",
                            detail={"hote": httpx.URL(url).host})
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True,
                                     event_hooks={"request": [crochet_requete]}) as http:
            rep = await http.post(url, content=b"List-Unsubscribe=One-Click",
                                  headers={"Content-Type": "application/x-www-form-urlencoded"})
    except DestinationInterdite as e:
        raise HTTPException(status_code=400, detail=f"Lien de désinscription refusé : {e}")
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"L'expéditeur n'a pas répondu ({type(e).__name__}).")
    return {"mode": "un_clic", "fait": rep.status_code < 400, "statut_http": rep.status_code}


# ─── Indésirables (plan mails-tri-pj, M2) ─────────────────────────────────────────────

class IndesirableIn(BaseModel):
    # False = « Ce n'est pas indésirable » (liste blanche) ; True = « Toujours indésirable » (liste noire).
    indesirable: bool


@router.post("/mail/messages/{mid}/indesirable", tags=["Mails"])
async def juger_indesirable(mid: str, body: IndesirableIn, db: AsyncSession = Depends(get_db),
                            qui=Depends(exiger_utilisateur)) -> dict:
    """
    Le geste de l'utilisateur sur un mail : son verdict est posé (`indesirable_par = "utilisateur"`, jamais
    réécrit), et l'EXPÉDITEUR entre dans sa liste blanche (ou noire) — ses autres mails sont rejugés tout de
    suite, les suivants le seront à la relève. Rien n'est déplacé ni écrit dans la boîte (T-1).
    """
    from models.mail import MailListeExpediteur, MailMessage
    from services.mail import indesirables
    from services.mail.releve import listes_de
    m, _c = await _message_a_moi(db, mid, qui)
    motif = indesirables.normaliser_motif(m.expediteur)
    if motif is None:
        raise HTTPException(422, "Ce mail n'a pas d'adresse d'expéditeur lisible.")
    liste = indesirables.NOIRE if body.indesirable else indesirables.BLANCHE
    existant = (await db.execute(select(MailListeExpediteur).where(
        MailListeExpediteur.utilisateur_id == qui.id, MailListeExpediteur.motif == motif))).scalar_one_or_none()
    if existant:
        existant.liste = liste
    else:
        db.add(MailListeExpediteur(utilisateur_id=qui.id, motif=motif, liste=liste))
    m.indesirable, m.indesirable_par = body.indesirable, "utilisateur"
    m.indesirable_raison = ("vous l'avez marqué « toujours indésirable »" if body.indesirable
                            else "vous l'avez marqué « pas indésirable »")
    await db.flush()
    listes = await listes_de(db, qui.id)
    mes = select(MailCompte.id).where(MailCompte.utilisateur_id == qui.id)
    autres = (await db.execute(select(MailMessage).where(
        MailMessage.compte_id.in_(mes), MailMessage.id != m.id,
        MailMessage.expediteur == m.expediteur))).scalars().all()
    rejuges = sum(1 for a in autres if indesirables.poser(a, a.entetes_tri, listes))
    await db.commit()
    return {"liste": liste, "motif": motif, "rejuges": rejuges}
