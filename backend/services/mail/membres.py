"""
Membres d'une boîte commune — plan-boite-commune, étape 1
=========================================================
Le propriétaire ouvre sa boîte à d'autres adultes du foyer, avec un droit (`proprietaire.DROITS`).
Ici : la liste, l'ajout ou le changement de droit, le retrait. Les contrôles d'accès restent dans
`proprietaire.py` ; les routes sont dans `routers/mail_membres.py`.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.auth import Utilisateur
from models.mail import MailCompte, MailCompteAcces
from services.erreurs_metier import ErreurMetier, Introuvable
from services.mail.proprietaire import DROITS


def _nom(u: Utilisateur) -> str:
    return u.nom or u.identifiant or "?"


async def noms_proprietaires(db: AsyncSession, comptes: list[MailCompte]) -> dict:
    """{id de boîte: nom de son propriétaire} — pour dire à un membre à qui est la boîte qu'il voit."""
    ids = {c.utilisateur_id for c in comptes}
    if not ids:
        return {}
    noms = {u.id: _nom(u) for u in (await db.execute(select(Utilisateur).where(Utilisateur.id.in_(ids)))).scalars()}
    return {c.id: noms.get(c.utilisateur_id) for c in comptes}


async def _adultes(db: AsyncSession) -> list[Utilisateur]:
    """Les adultes non bloqués du foyer : les seuls à qui une boîte peut être ouverte."""
    lignes = (await db.execute(select(Utilisateur).where(Utilisateur.bloque.is_(False))
                               .order_by(Utilisateur.nom, Utilisateur.identifiant))).scalars().all()
    return [u for u in lignes if u.role != "enfant"]


async def lister(db: AsyncSession, compte: MailCompte) -> dict:
    """Les membres de la boîte et les personnes qu'on peut encore ajouter (nom seul, jamais d'adresse)."""
    acces = {a.utilisateur_id: a for a in (await db.execute(
        select(MailCompteAcces).where(MailCompteAcces.compte_id == compte.id))).scalars()}
    adultes = await _adultes(db)
    noms = {u.id: _nom(u) for u in adultes}
    manquants = [i for i in acces if i not in noms]   # membre bloqué depuis : encore listé, pour pouvoir le retirer
    if manquants:
        for u in (await db.execute(select(Utilisateur).where(Utilisateur.id.in_(manquants)))).scalars():
            noms[u.id] = _nom(u)
    membres = sorted(({"utilisateur_id": str(i), "nom": noms.get(i, "?"), "droit": a.droit} for i, a in acces.items()),
                     key=lambda m: m["nom"].lower())
    candidats = [{"id": str(u.id), "nom": _nom(u)} for u in adultes
                 if u.id != compte.utilisateur_id and u.id not in acces]
    return {"membres": membres, "candidats": candidats}


async def definir(db: AsyncSession, compte: MailCompte, utilisateur_id: str, droit: str, par) -> None:
    """Ajoute la personne à la boîte, ou change son droit. Le commit reste à l'appelant."""
    if droit not in DROITS:
        raise ErreurMetier("Droit inconnu (lecture, traitement ou envoi).", 422)
    try:
        uid = uuid.UUID(str(utilisateur_id))
    except ValueError as e:
        raise Introuvable("Personne introuvable") from e
    if uid == compte.utilisateur_id:
        raise ErreurMetier("Le propriétaire a déjà tous les droits sur sa boîte.", 422)
    if uid not in {u.id for u in await _adultes(db)}:
        raise Introuvable("Personne introuvable")
    a = (await db.execute(select(MailCompteAcces).where(
        MailCompteAcces.compte_id == compte.id, MailCompteAcces.utilisateur_id == uid))).scalar_one_or_none()
    if a is None:
        db.add(MailCompteAcces(compte_id=compte.id, utilisateur_id=uid, droit=droit, ajoute_par=par.id))
    else:
        a.droit = droit


async def retirer(db: AsyncSession, compte: MailCompte, utilisateur_id: str) -> bool:
    """Retire la personne de la boîte ; False si elle n'en était pas membre. Le commit reste à l'appelant."""
    try:
        uid = uuid.UUID(str(utilisateur_id))
    except ValueError:
        return False
    a = (await db.execute(select(MailCompteAcces).where(
        MailCompteAcces.compte_id == compte.id, MailCompteAcces.utilisateur_id == uid))).scalar_one_or_none()
    if a is None:
        return False
    await db.delete(a)
    return True


async def deja_connectee_par(db: AsyncSession, adresse: str, qui) -> str | None:
    """Le nom de la personne qui a DÉJÀ connecté cette adresse (une autre que `qui`), sinon None. Sert à
    proposer le partage plutôt qu'une seconde connexion, qui ferait relever et trier la boîte deux fois."""
    from sqlalchemy import func
    c = (await db.execute(select(MailCompte).where(
        func.lower(MailCompte.adresse) == adresse.strip().lower(), MailCompte.utilisateur_id != qui.id)
        .order_by(MailCompte.created_at))).scalars().first()
    if c is None:
        return None
    return (await noms_proprietaires(db, [c])).get(c.id) or "une autre personne"
