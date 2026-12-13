"""
Ouvertures d'accès par personne — plan docs/plan-acces-par-dossier.md, étape 2 (12/12/2026)
===========================================================================================
Lire, ouvrir, fermer ce qu'une personne non administratrice voit (`models.acces.AccesOuverture`), et
l'APERÇU : combien de documents ces ouvertures donnent réellement (une catégorie IA ouvre parfois plus,
ou moins, que ce qu'on imagine — D3).

`condition_visible` est la règle en Python/SQLAlchemy, identique à celle que la base fait respecter
(fonction SQL `matotheque_doc_visible`, étape 3) : dossier (lui ou dessous) OU catégorie OU document.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import and_, delete, false, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.acces import TYPES_OUVERTURE, AccesOuverture
from models.document import Document
from models.metadata import MetadonneeIA
from models.auth import Utilisateur
from models.notification import Notification
from models.plaud import SOURCE as SOURCE_PLAUD
from services.acces import ADMIN
from services.erreurs_metier import Introuvable, Invalide
from utils.sql_like import commence_par

VALEUR_MAX = 4000


@dataclass(frozen=True)
class Ouverture:
    type: str
    valeur: str


def normaliser(type_: str, valeur: str) -> tuple[str, str]:
    """Contrôle et forme canonique d'une ouverture. Lève `Invalide` (message en français). PURE."""
    if type_ not in TYPES_OUVERTURE:
        raise Invalide(f"Type d'ouverture inconnu : « {type_} » (dossier, categorie ou document).")
    v = (valeur or "").strip()
    if not v or len(v) > VALEUR_MAX or any(ord(c) < 32 for c in v):
        raise Invalide("Valeur d'ouverture vide, trop longue ou illisible.")
    if type_ == "dossier":
        v = v.rstrip("/")
        if v == "wiki:":            # `wiki://` (les pages du wiki), sans ses « / » : le préfixe « wiki:/ » les couvre
            return type_, v
        if not v or v.endswith(":") or ("://" in v and v.count("/") < 3):
            # « smb: » ou « smb://hôte » seul ouvrirait tout le NAS d'un coup
            raise Invalide("Choisissez un dossier précis : on n'ouvre pas tout un serveur d'un coup.")
    elif type_ == "document":
        try:
            v = str(uuid.UUID(v))
        except ValueError:
            raise Invalide("Identifiant de document illisible.") from None
    return type_, v


def condition_visible(ouvertures: list[Ouverture]):
    """Condition SQLAlchemy sur `Document` : visible par ces ouvertures. Aucune ouverture = rien (D2)."""
    clauses = []
    for o in ouvertures:
        if o.type == "dossier":
            clauses.append(or_(Document.chemin == o.valeur, commence_par(Document.chemin, o.valeur + "/")))
        elif o.type == "document":
            clauses.append(Document.id == uuid.UUID(o.valeur))
    categories = sorted({o.valeur for o in ouvertures if o.type == "categorie"})
    if categories:
        # Une réunion PLAUD ne s'ouvre que nommément (ou par son dossier), jamais par sa catégorie.
        clauses.append(and_(Document.source != SOURCE_PLAUD, Document.id.in_(
            select(MetadonneeIA.document_id).where(MetadonneeIA.categorie.in_(categories)))))
    return or_(*clauses) if clauses else false()


async def ouvertures_de(db: AsyncSession, utilisateur_id: uuid.UUID) -> list[AccesOuverture]:
    return list((await db.execute(select(AccesOuverture).where(AccesOuverture.utilisateur_id == utilisateur_id)
                                  .order_by(AccesOuverture.type, AccesOuverture.valeur))).scalars().all())


async def noms_des_documents(db: AsyncSession, ouvertures: list[AccesOuverture]) -> dict[str, str]:
    """{identifiant: nom} des documents ouverts un par un (l'écran les nomme)."""
    ids = [uuid.UUID(o.valeur) for o in ouvertures if o.type == "document"]
    if not ids:
        return {}
    return {str(i): n for i, n in (await db.execute(select(Document.id, Document.nom).where(Document.id.in_(ids)))).all()}


async def _existante(db: AsyncSession, utilisateur_id: uuid.UUID, type_: str, valeur: str) -> AccesOuverture | None:
    return (await db.execute(select(AccesOuverture).where(
        AccesOuverture.utilisateur_id == utilisateur_id, AccesOuverture.type == type_,
        AccesOuverture.valeur == valeur))).scalars().first()


async def ouvrir(db: AsyncSession, utilisateur_id: uuid.UUID, type_: str, valeur: str,
                 par: str | None) -> AccesOuverture:
    """Ouvre (idempotent : la même ouverture deux fois n'en fait qu'une). N'engage pas."""
    type_, valeur = normaliser(type_, valeur)
    if type_ == "document" and await db.get(Document, uuid.UUID(valeur)) is None:
        raise Introuvable("Document introuvable.")
    if (deja := await _existante(db, utilisateur_id, type_, valeur)) is not None:
        return deja
    o = AccesOuverture(utilisateur_id=utilisateur_id, type=type_, valeur=valeur, cree_par=par)
    try:
        async with db.begin_nested():
            db.add(o)
    except IntegrityError:          # deux clics simultanés : l'autre l'a créée
        return await _existante(db, utilisateur_id, type_, valeur)
    return o


async def fermer(db: AsyncSession, utilisateur_id: uuid.UUID, ouverture_id: uuid.UUID) -> AccesOuverture:
    """Ferme une ouverture de CETTE personne (404 sinon). N'engage pas. Rend la ligne retirée."""
    o = await db.get(AccesOuverture, ouverture_id)
    if o is None or o.utilisateur_id != utilisateur_id:
        raise Introuvable("Ouverture introuvable.")
    await db.delete(o)
    return o


async def apercu(db: AsyncSession, ouvertures: list[Ouverture]) -> dict:
    """Combien de documents ces ouvertures donnent (copies exclues, comme partout), et pour chacune."""
    base = select(func.count()).select_from(Document).where(Document.doublon_de.is_(None))
    total = (await db.execute(base.where(condition_visible(ouvertures)))).scalar() or 0
    detail = []
    for o in ouvertures:
        n = (await db.execute(base.where(condition_visible([o])))).scalar() or 0
        detail.append({"type": o.type, "valeur": o.valeur, "documents": int(n)})
    return {"documents": int(total), "detail": detail}


# ─── « Partager avec… » : un document, une personne (étape 6) ────────────────────────────────────────

async def partages_du_document(db: AsyncSession, document_id: uuid.UUID) -> list[dict]:
    """Chaque personne non administratrice : voit-elle CE document, et par quoi (partage direct, ou son
    dossier / sa catégorie). Seul un partage direct se retire ici."""
    if await db.get(Document, document_id) is None:
        raise Introuvable("Document introuvable.")
    gens = (await db.execute(select(Utilisateur).where(Utilisateur.role != ADMIN)
                             .order_by(Utilisateur.nom, Utilisateur.identifiant))).scalars().all()
    rendu = []
    for p in gens:
        lignes = await ouvertures_de(db, p.id)
        direct = next((o for o in lignes if o.type == "document" and o.valeur == str(document_id)), None)
        autres = [Ouverture(o.type, o.valeur) for o in lignes if o.type != "document"]
        par_regle = bool(autres) and (await db.execute(select(Document.id).where(
            Document.id == document_id, condition_visible(autres)))).scalar_one_or_none() is not None
        rendu.append({"id": str(p.id), "nom": p.nom or p.identifiant, "role": p.role, "bloque": bool(p.bloque),
                      "ouverture_id": str(direct.id) if direct else None, "par_regle": par_regle})
    return rendu


def _cle_partage(document_id: str) -> str:
    return f"partage:{document_id}"


async def prevenir_partage(db: AsyncSession, utilisateur_id: uuid.UUID, document_id: str, par: str | None) -> None:
    """La cloche de la personne annonce le document partagé (une seule fois par document). N'engage pas."""
    cle = _cle_partage(document_id)
    if (await db.execute(select(Notification.id).where(Notification.utilisateur_id == utilisateur_id,
                                                       Notification.cle == cle).limit(1))).first() is not None:
        return
    doc = await db.get(Document, uuid.UUID(document_id))
    db.add(Notification(type="document_partage", titre=f"📄 « {doc.nom} » partagé avec vous",
                        contenu=f"{par or 'Un administrateur'} vous a ouvert ce document.",
                        utilisateur_id=utilisateur_id, cle=cle, lien=f"/ged?doc={document_id}"))


async def oublier_partage(db: AsyncSession, utilisateur_id: uuid.UUID, document_id: str) -> None:
    """Partage retiré : son annonce part avec lui (elle mènerait à une fiche fermée, et nomme le document)."""
    await db.execute(delete(Notification).where(Notification.utilisateur_id == utilisateur_id,
                                                Notification.cle == _cle_partage(document_id)))
