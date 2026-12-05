"""
Modèles de mail — plan mails, étape 16 (`services/mail/modeles.py`)
===================================================================
Personnels, comme une boîte : chacun ne voit et ne modifie que les siens.

- `GET    /mail/modeles`         : défauts (retouchés ou non) + modèles à soi, et les marqueurs possibles
- `POST   /mail/modeles`         : un modèle à soi
- `PUT    /mail/modeles/{ident}` : `defaut:<clé>` → la version retouchée du défaut ; sinon un modèle à soi
- `DELETE /mail/modeles/{ident}` : un modèle à soi est supprimé ; un défaut retouché revient au défaut (↺)
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.mail import MailModele
from services.acces import exiger_utilisateur_mail as exiger_utilisateur
from services.mail import modeles

router = APIRouter()

PREFIXE_DEFAUT = "defaut:"


class ModeleIn(BaseModel):
    nom: str = Field(max_length=500)
    objet: str = Field(default="", max_length=1000)
    texte: str = Field(max_length=modeles.TEXTE_MAX + 1000)


def _valide(body: ModeleIn) -> dict:
    try:
        return modeles.valider(body.nom, body.objet, body.texte)
    except modeles.ErreurModele as e:
        raise HTTPException(422, str(e)) from e


async def _les_miens(db: AsyncSession, qui) -> list[MailModele]:
    r = await db.execute(select(MailModele).where(MailModele.utilisateur_id == qui.id))
    return list(r.scalars().all())


async def _reponse(db: AsyncSession, qui) -> dict:
    return {"modeles": modeles.liste(await _les_miens(db, qui)),
            "marqueurs": [{"cle": k, "libelle": v} for k, v in modeles.MARQUEURS.items()]}


async def _a_moi(db: AsyncSession, ident: str, qui) -> MailModele:
    try:
        m = await db.get(MailModele, uuid.UUID(ident))
    except ValueError:
        m = None
    if m is None or m.cle_defaut or str(m.utilisateur_id) != str(qui.id):
        raise HTTPException(404, "Modèle introuvable")
    return m


async def _retouche(db: AsyncSession, cle: str, qui) -> MailModele | None:
    r = await db.execute(select(MailModele).where(MailModele.utilisateur_id == qui.id,
                                                  MailModele.cle_defaut == cle))
    return r.scalar_one_or_none()


def _cle_defaut(ident: str) -> str | None:
    if not ident.startswith(PREFIXE_DEFAUT):
        return None
    cle = ident[len(PREFIXE_DEFAUT):]
    if cle not in modeles.DEFAUTS:
        raise HTTPException(404, "Modèle introuvable")
    return cle


@router.get("/mail/modeles", tags=["Mails"])
async def lister(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    return await _reponse(db, qui)


@router.post("/mail/modeles", tags=["Mails"])
async def creer(body: ModeleIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    v = _valide(body)
    nb = await db.scalar(select(func.count()).select_from(MailModele).where(
        MailModele.utilisateur_id == qui.id, MailModele.cle_defaut.is_(None)))
    if (nb or 0) >= modeles.MODELES_MAX:
        raise HTTPException(409, f"Au plus {modeles.MODELES_MAX} modèles personnels : supprimez-en un d'abord.")
    m = MailModele(utilisateur_id=qui.id, cle_defaut=None, **v)
    db.add(m)
    await db.commit()
    return {"id": str(m.id), **await _reponse(db, qui)}


@router.put("/mail/modeles/{ident}", tags=["Mails"])
async def modifier(ident: str, body: ModeleIn, db: AsyncSession = Depends(get_db),
                   qui=Depends(exiger_utilisateur)) -> dict:
    v = _valide(body)
    cle = _cle_defaut(ident)
    if cle is None:
        m = await _a_moi(db, ident, qui)
        m.nom, m.objet, m.texte = v["nom"], v["objet"], v["texte"]
    else:
        m = await _retouche(db, cle, qui)
        d = modeles.DEFAUTS[cle]
        if (v["nom"], v["objet"], v["texte"]) == (d["nom"], d["objet"], d["texte"]):
            # Retoucher un défaut jusqu'à retomber dessus = revenir au défaut : pas de copie inutile.
            if m is not None:
                await db.delete(m)
        elif m is None:
            db.add(MailModele(utilisateur_id=qui.id, cle_defaut=cle, **v))
        else:
            m.nom, m.objet, m.texte = v["nom"], v["objet"], v["texte"]
    await db.commit()
    return await _reponse(db, qui)


@router.delete("/mail/modeles/{ident}", tags=["Mails"])
async def supprimer(ident: str, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Un modèle à soi : supprimé. Un défaut retouché : ↺ revient au texte par défaut. Un défaut intact : 409."""
    cle = _cle_defaut(ident)
    if cle is None:
        await db.delete(await _a_moi(db, ident, qui))
    else:
        m = await _retouche(db, cle, qui)
        if m is None:
            raise HTTPException(409, "Ce modèle est déjà le modèle par défaut.")
        await db.delete(m)
    await db.commit()
    return await _reponse(db, qui)
