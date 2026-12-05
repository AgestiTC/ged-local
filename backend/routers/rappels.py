"""
/api/rappels — rappels vocaux de rendez-vous par Home Assistant — plan mails/agenda, D7 (27/11/2026)
===================================================================================================
Les réglages sont PERSONNELS (chacun son agenda, sa personne HA, sa plage silencieuse). Matothèque
ne déclenche aucun rappel : elle teste une annonce sur demande et génère l'automatisation que
Home Assistant exécute — avec sa propre connaissance de la présence (décision D-6).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.rappels import RappelVocal
from services.acces import exiger_utilisateur
from services import maison_service, rappels_vocaux

log = get_logger(__name__)
router = APIRouter()

_ENTITE = r"^[a-z_]+\.[a-z0-9_]+$"
_HEURE = r"^([01]\d|2[0-3]):[0-5]\d$"


class ReglagesIn(BaseModel):
    calendrier: str | None = Field(default=None, pattern=_ENTITE, max_length=200)
    personne: str | None = Field(default=None, pattern=_ENTITE, max_length=200)
    mode: str = Field(default="satellite", pattern=r"^(satellite|tts)$")
    cible: str | None = Field(default=None, pattern=_ENTITE, max_length=200)
    tts: str | None = Field(default=None, pattern=_ENTITE, max_length=200)
    delai_minutes: int = Field(default=15, ge=0, le=240)
    silence_debut: str = Field(default="22:00", pattern=_HEURE)
    silence_fin: str = Field(default="07:30", pattern=_HEURE)


def _dict(r: RappelVocal | None) -> dict:
    if r is None:
        return ReglagesIn().model_dump()
    return {"calendrier": r.calendrier, "personne": r.personne, "mode": r.mode, "cible": r.cible, "tts": r.tts,
            "delai_minutes": r.delai_minutes, "silence_debut": r.silence_debut, "silence_fin": r.silence_fin}


def _http(e: rappels_vocaux.ErreurHA) -> HTTPException:
    return HTTPException(502, str(e))


@router.get("/rappels/reglages", tags=["Rappels vocaux"])
async def lire_reglages(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    r = _dict(await db.get(RappelVocal, qui.id))
    return {"reglages": r, "manques": rappels_vocaux.verifier(r), "ha_configure": maison_service.configure()}


@router.put("/rappels/reglages", tags=["Rappels vocaux"])
async def ecrire_reglages(body: ReglagesIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    r = await db.get(RappelVocal, qui.id)
    if r is None:
        r = RappelVocal(utilisateur_id=qui.id)
        db.add(r)
    for champ, v in body.model_dump().items():
        setattr(r, champ, v)
    await db.commit()
    d = _dict(r)
    return {"reglages": d, "manques": rappels_vocaux.verifier(d), "ha_configure": maison_service.configure()}


@router.get("/rappels/home-assistant", tags=["Rappels vocaux"])
async def entites_home_assistant(qui=Depends(exiger_utilisateur)) -> dict:
    """Agendas, personnes, assistants vocaux, enceintes et voix connus de Home Assistant."""
    if not maison_service.configure():
        return {"configure": False, **{v: [] for v in rappels_vocaux.DOMAINES.values()}}
    try:
        return {"configure": True, **await rappels_vocaux.entites()}
    except rappels_vocaux.ErreurHA as e:
        raise _http(e) from e


@router.post("/rappels/tester", tags=["Rappels vocaux"])
async def tester(body: ReglagesIn, qui=Depends(exiger_utilisateur)) -> dict:
    """Annonce d'essai avec les réglages AFFICHÉS (pas forcément enregistrés). Échec = message, pas d'exception."""
    try:
        await rappels_vocaux.annoncer(body.model_dump())
    except rappels_vocaux.ErreurHA as e:
        log.warning("Annonce d'essai échouée", erreur=str(e))
        return {"ok": False, "erreur": str(e)}
    log.info("Annonce d'essai envoyée", mode=body.mode)
    return {"ok": True, "erreur": None}


@router.get("/rappels/automatisation", tags=["Rappels vocaux"])
async def generer(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """L'automatisation Home Assistant (YAML) tirée des réglages ENREGISTRÉS."""
    r = _dict(await db.get(RappelVocal, qui.id))
    try:
        return {"yaml": rappels_vocaux.automatisation(r, getattr(qui, "nom", "") or "")}
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
