"""
Rendez-vous et tâche DEPUIS un mail — plan mails/agenda, D5c et D6c (`services/mail/depuis_mail.py`)
=====================================================================================================
- `POST /mail/messages/{mid}/proposer`  {quoi: "rdv" | "tache"} : ce que la fenêtre pré-remplit, lu par
  l'IA LOCALE dans le mail (relu sur la boîte en LECTURE SEULE). La note finit par la ligne « Depuis le
  mail … » ; `ia` faux + `motif` quand l'IA n'a rien pu proposer (la fenêtre s'ouvre quand même).

La création passe par les routes existantes, avec `mail_id` : `POST /agenda/evenements` et `POST /taches`
(le lien est gardé dans `mail_liens`, par l'UID iCalendar). Une boîte est personnelle : seulement mes mails.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.acces import exiger_utilisateur_mail as exiger_utilisateur
from services.mail import depuis_mail, reponse
from services.mail.originaux import lire_original as _brut
from services.mail.proprietaire import message_a_moi as _message_a_moi

router = APIRouter()


class ProposerIn(BaseModel):
    quoi: Literal["rdv", "tache"]


@router.post("/mail/messages/{mid}/proposer", tags=["Mails"])
async def proposer(mid: str, body: ProposerIn, db: AsyncSession = Depends(get_db),
                   qui=Depends(exiger_utilisateur)) -> dict:
    """Le RDV ou la tâche que ce mail annonce, proposé par l'IA locale — rien n'est créé ici."""
    # Boîte commune : lire suffit — le RDV ou la tâche ira dans l'agenda ou la liste de la personne connectée.
    m, c = await _message_a_moi(db, mid, qui, droit="lecture")
    entetes = reponse.lire_entetes(await _brut(db, c, m))
    r = await depuis_mail.proposer(entetes, body.quoi, objet=entetes.get("objet") or m.objet)
    source = depuis_mail.ligne_source(m.objet, m.expediteur_nom, m.expediteur, m.date)
    r["proposition"]["note"] = depuis_mail.avec_source(r["proposition"]["note"], source)
    r["mail"] = {"id": str(m.id), "objet": m.objet, "expediteur": m.expediteur, "expediteur_nom": m.expediteur_nom}
    return r
