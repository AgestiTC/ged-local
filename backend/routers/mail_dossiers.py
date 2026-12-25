"""
API — dossiers IMAP d'une boîte, en lecture (plan mails-ecrire-boite, étape 1).

- `GET   /api/mail/dossiers?compte_id=` : l'arbre des dossiers de mes boîtes tel que le serveur le donne (`LIST` relu
  à chaque relève), avec usage spécial (RFC 6154), état « suivi » et compteurs du cache.
- `PATCH /api/mail/dossiers/{did}` `{suivi}` : cocher / décocher « suivre ce dossier » (décision B5). Cocher lance
  une relève de la boîte ; décocher retire ses mails du cache. La réception et le Spam sont toujours suivis (400).
  `{libelle}` (étape 3) : renommer le dossier sur le serveur (jamais un dossier à usage spécial).
- `POST /api/mail/dossiers` `{compte_id, libelle, parent_id?}` (étape 3) : créer un dossier (sous-dossier avec le
  délimiteur du serveur) ; `DELETE /api/mail/dossiers/{did}` : supprimer un dossier VIDE (409 sinon).
- `POST /api/mail/messages/deplacer` `{ids, dossier_id}` (étape 3) : déplacer des mails vers un dossier du serveur
  (`UID MOVE`, sinon copie + suppression), journalisé dans `mail_actions` (`classer_dossier`, mode manuel) et
  annulable par `POST /api/mail/actions/{id}/annuler` (retour). Le dossier cible devient suivi.
Seules mes boîtes.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.mail import MailCompte, MailMessage
from services.acces import exiger_utilisateur_mail as exiger_utilisateur
from services.mail import connexion, deplacement, dossiers, traitement
from services.mail.proprietaire import la_mienne

log = get_logger(__name__)
router = APIRouter()


class SuiviIn(BaseModel):
    suivi: bool | None = None
    libelle: str | None = Field(default=None, max_length=200)


class CreerIn(BaseModel):
    compte_id: str
    libelle: str = Field(max_length=200)
    parent_id: str | None = None


class DeplacerIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)
    dossier_id: str


async def _mes_boites(db: AsyncSession, qui, compte_id: str | None) -> list:
    from services.mail import proprietaire   # mes boîtes et les boîtes communes ouvertes à moi (lecture)
    req = select(MailCompte).where(MailCompte.id.in_(proprietaire.boites_accessibles(qui.id))).order_by(MailCompte.created_at)
    if compte_id:
        req = req.where(MailCompte.id == compte_id)
    boites = (await db.execute(req)).scalars().all()
    if compte_id and not boites:
        raise HTTPException(404, "Boîte introuvable")
    return list(boites)


@router.get("/mail/dossiers", tags=["Mails"])
async def lister_dossiers(compte_id: str | None = None, db: AsyncSession = Depends(get_db),
                          qui=Depends(exiger_utilisateur)) -> dict:
    """L'arbre des dossiers de mes boîtes (ordre du serveur), compteurs du cache pour les dossiers suivis."""
    boites = await _mes_boites(db, qui, compte_id)
    return {"dossiers": await dossiers.lister(db, boites)}


@router.patch("/mail/dossiers/{did}", tags=["Mails"])
async def suivre_dossier(did: str, body: SuiviIn, db: AsyncSession = Depends(get_db),
                         qui=Depends(exiger_utilisateur)) -> dict:
    """« Suivre ce dossier » : coché, ses mails sont relevés (une relève part tout de suite) ; décoché, ils
    quittent le cache. Réception, Spam et dossiers sans mails : refusés (400)."""
    d = await dossiers.dossier_a_moi(db, did, qui.id)
    if d is None:
        raise HTTPException(404, "Dossier introuvable")
    compte = await db.get(MailCompte, d.compte_id)
    if body.libelle is not None:
        try:
            await dossiers.renommer(db, compte, d, body.libelle)
        except (dossiers.ErreurDossier, ValueError) as e:
            raise HTTPException(400, str(e))
        except connexion.ErreurConnexion as e:
            raise HTTPException(502, str(e))
    lancee = False
    if body.suivi is not None:
        try:
            await dossiers.changer_suivi(db, d, body.suivi)
        except ValueError as e:
            raise HTTPException(400, str(e))
        if body.suivi:
            lancee = await dossiers.enfiler_releve(db, compte)
    await db.commit()
    nombres = await dossiers.compteurs(db, [d.compte_id])
    return {"dossier": dossiers.dossier_dict(d, *nombres.get((d.compte_id, dossiers.nom_cache(d)), (0, 0))),
            "releve_lancee": lancee}


@router.post("/mail/dossiers", status_code=201, tags=["Mails"])
async def creer_dossier(body: CreerIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Crée un dossier sur le serveur (sous `parent_id` s'il est donné) et rend sa ligne, arbre relu."""
    compte = await la_mienne(db, body.compte_id, qui)
    parent = None
    if body.parent_id:
        parent = await dossiers.dossier_a_moi(db, body.parent_id, qui.id)
        if parent is None or parent.compte_id != compte.id:
            raise HTTPException(404, "Dossier parent introuvable")
    try:
        d = await dossiers.creer(db, compte, body.libelle, parent)
    except (dossiers.ErreurDossier, ValueError) as e:
        raise HTTPException(400, str(e))
    except connexion.ErreurConnexion as e:
        raise HTTPException(502, str(e))
    await db.commit()
    return {"dossier": dossiers.dossier_dict(d)}


@router.delete("/mail/dossiers/{did}", tags=["Mails"])
async def supprimer_dossier(did: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Supprime un dossier VIDE du serveur (409 s'il contient des mails ou des sous-dossiers, 400 s'il est spécial)."""
    d = await dossiers.dossier_a_moi(db, did, qui.id)
    if d is None:
        raise HTTPException(404, "Dossier introuvable")
    compte = await db.get(MailCompte, d.compte_id)
    nom = d.nom
    try:
        await dossiers.supprimer(db, compte, d)
    except dossiers.ErreurDossier as e:
        raise HTTPException(400 if "usage spécial" in str(e) else 409, str(e))
    except connexion.ErreurConnexion as e:
        raise HTTPException(502, str(e))
    await db.commit()
    return {"supprime": nom}


@router.post("/mail/messages/deplacer", tags=["Mails"])
async def deplacer_messages(body: DeplacerIn, db: AsyncSession = Depends(get_db),
                            qui=Depends(exiger_utilisateur)) -> dict:
    """Déplace les mails `ids` (d'UNE de mes boîtes) vers le dossier `dossier_id`, sur le serveur. Journalisé et
    annulable (`POST /api/mail/actions/{id}/annuler`). Le dossier cible devient suivi."""
    cible = await dossiers.dossier_a_moi(db, body.dossier_id, qui.id, droit="traitement")
    if cible is None:
        raise HTTPException(404, "Dossier introuvable")
    compte = await db.get(MailCompte, cible.compte_id)
    try:
        ids = [uuid.UUID(i) for i in body.ids]
    except ValueError:
        raise HTTPException(404, "Mail introuvable")
    mails = (await db.execute(select(MailMessage).where(MailMessage.id.in_(ids)))).scalars().all()
    if len(mails) != len(set(ids)):
        raise HTTPException(404, "Un de ces mails n'est plus dans Mes mails.")
    try:
        actions = await deplacement.deplacer(db, compte, list(mails), cible, par=qui.id)
    except deplacement.ErreurDeplacement as e:
        await db.commit()      # un groupe déjà déplacé sur le serveur reste suivi dans le cache
        raise HTTPException(409, str(e))
    except connexion.ErreurConnexion as e:
        await db.commit()
        raise HTTPException(502, str(e))
    await db.commit()
    log.info("Mails déplacés à la demande", compte=str(compte.id), vers=cible.nom, nb=len(actions))
    return {"deplaces": len(actions), "actions": [traitement.action_dict(a) for a in actions],
            "dossier": dossiers.dossier_dict(cible)}
