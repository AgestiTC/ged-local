"""
/api/maison/lecture — lire une réponse de l'IA à voix haute sur un appareil de la maison (14/12/2026)
====================================================================================================
Chacun choisit SON appareil et sa voix. Chaque lecture est un clic. Une voix qui n'est pas connue comme
locale exige `confirme_internet` à chaque fois : le texte d'un document pourrait sortir de la maison.
Le texte lu n'est jamais journalisé.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.lecture_voix import LectureVoix
from services import lecture_voix as lecture, maison_service
from services.acces import exiger_utilisateur

log = get_logger(__name__)
router = APIRouter()


class ChoixIn(BaseModel):
    cible: str = Field(pattern=lecture.MOTIF_CIBLE, max_length=200)
    nom: str = Field(min_length=1, max_length=200)
    tts: str | None = Field(default=None, pattern=lecture.MOTIF_TTS, max_length=200)
    voix_locale: bool = False

    @model_validator(mode="after")
    def _voix_pour_une_enceinte(self):
        if self.cible.startswith("media_player."):
            if not self.tts:
                raise ValueError("une enceinte a besoin d'une voix")
        else:
            self.tts = None                       # l'assistant vocal parle avec SA voix
        return self


class LireIn(BaseModel):
    texte: str = Field(min_length=1, max_length=400_000)
    confirme_internet: bool = False
    document: bool = False                        # texte extrait d'un document, pas une réponse en Markdown


def _dict(r: LectureVoix | None) -> dict | None:
    if r is None:
        return None
    return {"cible": r.cible, "nom": r.nom, "tts": r.tts, "arretable": r.cible.startswith("media_player."),
            "locale": r.voix_locale or lecture.voix_reconnue_locale(r.tts), "voix_locale": r.voix_locale}


def _http(e: lecture.ErreurHA) -> HTTPException:
    return HTTPException(502, str(e))


async def _choix(db: AsyncSession, qui) -> LectureVoix:
    r = await db.get(LectureVoix, qui.id)
    if r is None:
        raise HTTPException(422, "Choisissez d'abord l'appareil qui doit lire.")
    return r


@router.get("/maison/lecture", tags=["Maison"])
async def etat(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Sans appel à Home Assistant : dit seulement si le bouton a lieu d'être, et le choix retenu."""
    return {"configure": maison_service.configure(), "choix": _dict(await db.get(LectureVoix, qui.id))}


@router.get("/maison/lecture/appareils", tags=["Maison"])
async def lister(qui=Depends(exiger_utilisateur)) -> dict:
    try:
        return await lecture.appareils()
    except lecture.ErreurHA as e:
        raise _http(e) from e


@router.put("/maison/lecture", tags=["Maison"])
async def choisir(body: ChoixIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    r = await db.get(LectureVoix, qui.id)
    if r is None:
        r = LectureVoix(utilisateur_id=qui.id)
        db.add(r)
    for champ, v in body.model_dump().items():
        setattr(r, champ, v)
    await db.commit()
    return {"configure": maison_service.configure(), "choix": _dict(r)}


@router.post("/maison/lecture", tags=["Maison"])
async def lire(body: LireIn, db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    r = await _choix(db, qui)
    choix = _dict(r)
    if not choix["locale"] and not body.confirme_internet:
        raise HTTPException(409, "Cette voix n'est peut-être pas locale : le texte pourrait sortir sur Internet. "
                                 "Confirmez la lecture.")
    texte = lecture.texte_a_lire(lecture.phrases_de_document(body.texte) if body.document else body.texte)
    if not texte:
        raise HTTPException(422, "Il n'y a rien à lire ici.")
    cible, tts, nom = r.cible, r.tts, r.nom
    await db.commit()                             # ne pas garder la connexion pendant l'attente de Home Assistant
    try:
        await lecture.lire(cible, tts, texte)
    except lecture.ErreurHA as e:
        raise _http(e) from e
    log.info("Lecture à voix haute", appareil=cible, caracteres=len(texte))
    return {"nom": nom, "coupe": texte.endswith(lecture.SUITE), "secondes": max(3, round(len(texte) / 14))}


@router.post("/maison/lecture/arreter", tags=["Maison"])
async def arreter(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    r = await _choix(db, qui)
    try:
        await lecture.arreter(r.cible)
    except lecture.ErreurHA as e:
        raise _http(e) from e
    return {"arrete": True}
