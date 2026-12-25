"""
Vues et sérialisation des mails — plan cohérence-structure, étape 11, lot C
===========================================================================
Filtres SQL de « Mes mails » (vue principale, indésirables, statut affiché…), compteurs de l'en-tête
(✉ D9) et sérialisation d'un message. Déplacé tel quel de `routers/mail.py` : le briefing, les
contacts et la cloche ne dépendent plus d'un routeur. `_filtre_messages` reste dans le routeur.
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.mail import MailCompte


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
    from services.mail import proprietaire
    mes = proprietaire.boites_accessibles(utilisateur_id)   # mes boîtes et les boîtes communes ouvertes à moi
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


async def noms_utilisateurs(db: AsyncSession, ids: set) -> dict:
    from models.auth import Utilisateur
    ids = {i for i in ids if i}
    if not ids:
        return {}
    rows = (await db.execute(select(Utilisateur.id, Utilisateur.nom, Utilisateur.identifiant)
                             .where(Utilisateur.id.in_(ids)))).all()
    return {i: (nom or ident or "?") for i, nom, ident in rows}


def message_dict(m, noms: dict) -> dict:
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
