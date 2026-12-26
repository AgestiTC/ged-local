"""
/api/assistant/briefing — briefing « tasse de café » — plan mails/agenda, D8 (27/11/2026)
=========================================================================================
Le résumé du jour de la personne connectée (services/briefing.py) :

  GET    /assistant/briefing                 → le briefing du jour (rangé, sinon la liste calculée à l'instant)
  POST   /assistant/briefing                 → (re)préparer avec l'IA locale (job durable `briefing`)
  GET    /assistant/briefing/acces           → le jeton Home Assistant existe-t-il ? (jamais le jeton)
  POST   /assistant/briefing/acces           → créer / remplacer le jeton (montré UNE fois)
  DELETE /assistant/briefing/acces           → révoquer
  GET    /assistant/briefing/home-assistant  → les morceaux à coller dans HA (secret, commande REST, automatisation)
  GET    /briefing/voix                     → le texte, pour HA — authentifié par SON jeton personnel
  GET    /briefing/foyer                    → les échéances des dossiers du FOYER (compte HA « famille »),
                                              avec le jeton personnel de n'importe quel membre

`/voix` et `/foyer` sont sur la liste blanche du contrôle d'accès (comme la publication de la passerelle wiki) : il
n'accepte NI session NI jeton d'automate, seulement le jeton du briefing, qui n'ouvre que le briefing de
sa personne. Les jetons d'automates, eux, n'atteignent rien d'autre ici (données personnelles).
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.briefing import BriefingAcces
from models.rappels import RappelVocal
from services.acces import exiger_utilisateur
from services import briefing, jetons_api, rappels_vocaux

log = get_logger(__name__)
router = APIRouter()

PREFIXE_JETON = "brf_"


@router.get("/assistant/briefing", tags=["Briefing"])
async def lire(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    return {**await briefing.du_jour(db, qui.id), "en_cours": await briefing.en_cours(db, qui.id)}


@router.post("/assistant/briefing", tags=["Briefing"])
async def preparer(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Prépare le briefing du jour avec l'IA locale — en file (servi avant les lots), jamais dans la requête."""
    job_id = await briefing.demander(db, qui.id)
    return {"en_cours": True, "job_id": job_id}


# ─── Jeton personnel pour Home Assistant ──────────────────────────────────────────────

@router.get("/assistant/briefing/acces", tags=["Briefing"])
async def etat_acces(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    a = await db.get(BriefingAcces, qui.id)
    return {"actif": a is not None, "cree_le": a.cree_le.isoformat() if a and a.cree_le else None,
            "utilise_le": a.utilise_le.isoformat() if a and a.utilise_le else None}


@router.post("/assistant/briefing/acces", tags=["Briefing"])
async def creer_acces(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Nouveau jeton (l'ancien cesse aussitôt de marcher). Montré UNE seule fois : seul son hash est gardé."""
    jeton = PREFIXE_JETON + secrets.token_urlsafe(32)
    a = await db.get(BriefingAcces, qui.id)
    if a is None:
        a = BriefingAcces(utilisateur_id=qui.id, empreinte=jetons_api.empreinte(jeton))
        db.add(a)
    else:
        a.empreinte, a.cree_le, a.utilise_le = jetons_api.empreinte(jeton), datetime.now(timezone.utc), None
    await db.commit()
    log.info("Jeton du briefing (re)créé")
    return {"jeton": jeton, "avertissement": "Copiez ce jeton MAINTENANT : il ne sera plus jamais affiché."}


@router.delete("/assistant/briefing/acces", tags=["Briefing"])
async def revoquer_acces(db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    a = await db.get(BriefingAcces, qui.id)
    if a is not None:
        await db.delete(a)
        await db.commit()
        log.info("Jeton du briefing révoqué")
    return {"actif": False}


@router.get("/assistant/briefing/home-assistant", tags=["Briefing"])
async def configuration_ha(base: str = Query(..., max_length=200), heure: str = Query("07:30"),
                           capteur: str | None = Query(None, max_length=200),
                           db: AsyncSession = Depends(get_db), qui=Depends(exiger_utilisateur)) -> dict:
    """Les trois morceaux à coller dans HA. La personne et le haut-parleur sont ceux des rappels vocaux (D7)."""
    r = await db.get(RappelVocal, qui.id)
    reglages = {} if r is None else {"calendrier": r.calendrier, "personne": r.personne, "mode": r.mode,
                                     "cible": r.cible, "tts": r.tts}
    try:
        return rappels_vocaux.automatisation_briefing(reglages, base=base.rstrip("/"), nom=getattr(qui, "nom", "") or "",
                                                      heure=heure, capteur=capteur or None)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


async def personne_du_jeton(authorization: str | None = Header(default=None),
                            db: AsyncSession = Depends(get_db)) -> BriefingAcces:
    """Le jeton du briefing (`Authorization: Bearer brf_…`) → sa personne. 401 sinon, sans dire pourquoi."""
    jeton = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else ""
    if not jeton.startswith(PREFIXE_JETON):
        raise HTTPException(401, "Jeton du briefing absent ou invalide.")
    a = (await db.execute(select(BriefingAcces).where(
        BriefingAcces.empreinte == jetons_api.empreinte(jeton)))).scalar_one_or_none()
    if a is None:
        raise HTTPException(401, "Jeton du briefing absent ou invalide.")
    return a


async def _refuser_si_menu_ferme(db: AsyncSession, utilisateur_id) -> None:
    """
    Ce jeton passe à côté du contrôle d'accès : il applique donc lui-même la règle D5 du plan menus par
    personne — pas de briefing lu si l'agenda, les mails ou les tâches sont fermés à la personne.
    """
    from models.auth import Utilisateur
    from services import modules_acces, modules_fermes
    u = await db.get(Utilisateur, utilisateur_id)
    if u is None:
        raise HTTPException(401, "Jeton du briefing absent ou invalide.")
    fermes = await modules_fermes.lire(db, u.id, u.role)
    if modules_acces.module_ferme(modules_acces.BRIEFING[0], fermes) is not None:
        raise HTTPException(403, "Ce menu n'est pas ouvert à votre compte")


@router.get("/briefing/voix", tags=["Briefing"])
async def voix(a: BriefingAcces = Depends(personne_du_jeton), db: AsyncSession = Depends(get_db)) -> dict:
    """
    Le texte à lire (Home Assistant). Jamais d'IA ici : le briefing rangé, sinon la liste du moment.
    `elements` : ce sur quoi s'appuie le texte, avec À QUI chaque élément se rapporte (`concerne` =
    titulaire | autre | inconnue, `personne`, `date` AAAA-MM-JJ, `source`) — HA peut contrôler avant de lire.
    """
    await _refuser_si_menu_ferme(db, a.utilisateur_id)
    b = await briefing.du_jour(db, a.utilisateur_id)
    a.utilise_le = datetime.now(timezone.utc)
    await db.commit()
    return {"jour": b["jour"], "texte": b["texte"], "par": b["par"],
            "elements": [briefing.element_voix(s) for s in b.get("sources") or []]}


@router.get("/briefing/foyer", tags=["Briefing"])
async def foyer(a: BriefingAcces = Depends(personne_du_jeton), db: AsyncSession = Depends(get_db)) -> dict:
    """
    Le briefing du FOYER (Home Assistant, compte « famille ») : SEULEMENT les échéances des dossiers des
    7 prochains jours — le planning commun que la cloche montre à tous. Jamais d'agenda, de tâche ni de
    mail : ce sont les données de chacun, et le jeton d'un membre ne les ouvre pas ici. Pas d'IA, pas de
    tutoiement. Même format que `/voix` (`elements` : `concerne` = autre + `personne` pour une échéance
    nommée, inconnue + null pour celle de la famille).
    """
    r = await briefing.foyer(db)
    a.utilise_le = datetime.now(timezone.utc)
    await db.commit()
    return r
