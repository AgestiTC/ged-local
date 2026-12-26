"""
Router Dossiers thématiques — flux RSS et veille : /api/dossiers/{ref}/flux, /veille, éléments lus ou promus.

Découpé de routers/dossiers.py (plan cohérence-structure, étape 14, lot D) : chemins inchangés.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.dossier import DossierThematique, Ressource
from models.flux_rss import FluxRss, VeilleItem
from services.dossier_seed import _cle_ressource
from services.rss_service import PAUSE_APRES, rafraichir_dossier
from services.dossiers_thematiques import get_dossier as _get_dossier
from services import runtime_config, veille_auto, veille_lectures as lectures


log = get_logger(__name__)
router = APIRouter()


def personne_veille(request: Request):
    """La personne connectée, ou `None` (authentification éteinte) : le « lu » est alors commun."""
    return getattr(request.state, "utilisateur", None)


def _uid(qui) -> uuid.UUID | None:
    return getattr(qui, "id", None)


def _exiger(qui):
    """Suivre une veille est personnel : il faut savoir qui suit."""
    if qui is None:
        raise HTTPException(status_code=409, detail="Connectez-vous : suivre une veille est personnel.")
    return qui


# ─── Veille RSS ────────────────────────────────────────────────────────────────
# Un dossier peut s'abonner à des flux RSS/Atom. Le téléchargement se déclenche sur
# action explicite (POST …/veille/refresh, confirmée), ou automatiquement pour un
# dossier coché par un administrateur, interrupteur général allumé (services/veille_auto).

class FluxIn(BaseModel):
    url: str = Field(min_length=4, description="URL du flux RSS/Atom")
    titre: str | None = None


class ItemLu(BaseModel):
    lu: bool = True


class PromouvoirIn(BaseModel):
    type: str = "article"
    groupe: str | None = None


class ReleveAutoIn(BaseModel):
    actif: bool


class VeilleAutoIn(BaseModel):
    """Réglages du relevé automatique : un champ absent reste tel quel."""
    active: bool | None = None
    heures: int | None = Field(default=None, ge=veille_auto.HEURES_MIN, le=veille_auto.HEURES_MAX)


def _serialiser_flux(f: FluxRss, non_lus: int = 0) -> dict:
    erreurs = f.erreurs_suivies or 0
    return {
        "id": str(f.id), "url": f.url, "titre": f.titre, "actif": f.actif,
        "dernier_fetch": f.dernier_fetch.isoformat() if f.dernier_fetch else None,
        "dernier_etat": f.dernier_etat, "non_lus": non_lus,
        "erreurs_suivies": erreurs, "en_pause": erreurs >= PAUSE_APRES,
    }


def _serialiser_item(it: VeilleItem, source: str | None = None, lu: bool | None = None) -> dict:
    """`lu` = le « lu » de la personne qui regarde (par défaut, la colonne commune)."""
    return {
        "id": str(it.id), "flux_id": str(it.flux_id), "source": source,
        "titre": it.titre, "url": it.url, "auteur": it.auteur, "resume": it.resume,
        "date_pub": it.date_pub.isoformat() if it.date_pub else None,
        "lu": it.lu if lu is None else bool(lu), "promu": it.promu,
    }


async def _get_flux(db: AsyncSession, fid: str) -> FluxRss:
    try:
        f = await db.get(FluxRss, uuid.UUID(fid))
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de flux invalide")
    if not f:
        raise HTTPException(status_code=404, detail="Flux introuvable")
    return f


async def _get_item(db: AsyncSession, item_id: str) -> VeilleItem:
    try:
        it = await db.get(VeilleItem, uuid.UUID(item_id))
    except ValueError:
        raise HTTPException(status_code=400, detail="ID d'item invalide")
    if not it:
        raise HTTPException(status_code=404, detail="Item de veille introuvable")
    return it


@router.get("/dossiers/{ref}/flux", tags=["Dossiers"])
async def lister_flux(ref: str, db: AsyncSession = Depends(get_db), qui=Depends(personne_veille)) -> dict:
    """Flux abonnés au dossier + articles à lire par flux, POUR LA PERSONNE qui regarde.
    `abonne` : si elle suit cette veille (`None` sans identité : le bouton « Suivre » est masqué)."""
    d = await _get_dossier(db, ref)
    flux = (await db.execute(
        select(FluxRss).where(FluxRss.dossier_id == d.id).order_by(FluxRss.created_at)
    )).scalars().all()
    uid = _uid(qui)
    non_lus = await lectures.non_lus_par_flux(db, uid, d.id)   # un seul GROUP BY
    total = sum(non_lus.values())
    abonne = None if uid is None else await lectures.est_abonne(db, uid, d.id)
    return {"flux": [_serialiser_flux(f, non_lus.get(f.id, 0)) for f in flux], "non_lus": total,
            "abonne": abonne, "releve_auto": bool(d.releve_auto)}


@router.post("/dossiers/{ref}/flux", status_code=201, tags=["Dossiers"])
async def ajouter_flux(ref: str, body: FluxIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Abonne le dossier à un flux RSS/Atom. Le contenu n'est PAS téléchargé ici
    (aucune sortie réseau) — l'utilisateur lance ensuite « Rafraîchir la veille »."""
    d = await _get_dossier(db, ref)
    url = body.url.strip()
    if not url.lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="L'URL doit commencer par http:// ou https://")
    f = FluxRss(dossier_id=d.id, url=url, titre=(body.titre or None))
    db.add(f)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Ce flux est déjà abonné à ce dossier")
    await db.refresh(f)
    log.info("Flux RSS abonné", dossier=d.slug, url=url)
    return _serialiser_flux(f)


@router.delete("/dossiers/flux/{fid}", tags=["Dossiers"])
async def supprimer_flux(fid: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Désabonne un flux (ses items de veille partent en cascade)."""
    f = await _get_flux(db, fid)
    url = f.url
    await db.delete(f)
    await db.commit()
    return {"message": f"Flux « {f.titre or url} » désabonné"}


@router.post("/dossiers/{ref}/veille/refresh", tags=["Dossiers"])
async def rafraichir_veille(ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    """
    ⚠️ SORTIE RÉSEAU (action explicite de l'utilisateur) : télécharge tous les flux
    actifs du dossier et enregistre les nouveautés. Robuste flux par flux.
    """
    d = await _get_dossier(db, ref)
    return await rafraichir_dossier(db, d.id)


# ─── Relevé automatique (plan-veille-thematique, étape 2) — ADMINISTRATEURS (services/acces.py) ──

@router.get("/dossiers/veille/auto", tags=["Dossiers"])
async def lire_veille_auto(db: AsyncSession = Depends(get_db)) -> dict:
    """Interrupteur général, intervalle, et chaque dossier autorisé avec ses flux : ce qui sort, et vers où."""
    await runtime_config.rafraichir_si_perime(db)
    return await veille_auto.etat(db)


@router.put("/dossiers/veille/auto", tags=["Dossiers"])
async def regler_veille_auto(body: VeilleAutoIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Allume ou coupe TOUT relevé automatique, et règle l'intervalle (en heures)."""
    data: dict[str, str] = {}
    if body.active is not None:
        data["veille_auto_active"] = "true" if body.active else "false"
    if body.heures is not None:
        data["veille_auto_heures"] = str(body.heures)
    if data:
        await runtime_config.set_many(db, data)
        await db.commit()
        log.info("Veille : réglages du relevé automatique", **data)
    return await veille_auto.etat(db)


@router.put("/dossiers/{ref}/veille/releve-auto", tags=["Dossiers"])
async def regler_releve_auto(ref: str, body: ReleveAutoIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Coche ou décoche « Relever automatiquement » pour ce dossier (sans effet si l'interrupteur est éteint)."""
    d = await _get_dossier(db, ref)
    d.releve_auto = body.actif
    await db.commit()
    log.info("Veille : relevé automatique du dossier", dossier=d.slug, actif=body.actif)
    return {"releve_auto": body.actif, "interrupteur": veille_auto.active()}


@router.get("/dossiers/{ref}/veille", tags=["Dossiers"])
async def lister_veille(ref: str, non_lus: bool = False, limit: int = 100,
                        db: AsyncSession = Depends(get_db), qui=Depends(personne_veille)) -> dict:
    """Items de veille du dossier (récents d'abord), lus ou non POUR LA PERSONNE qui regarde.
    `non_lus=true` → seulement ce qu'elle n'a pas lu."""
    d = await _get_dossier(db, ref)
    uid = _uid(qui)
    lu = lectures.lu_effectif(uid)
    q = lectures.joindre(
        select(VeilleItem, FluxRss.titre, lu).join(FluxRss, VeilleItem.flux_id == FluxRss.id), uid
    ).where(VeilleItem.dossier_id == d.id, VeilleItem.promu.is_(False))
    if non_lus:
        q = q.where(lu.is_(False))
    q = q.order_by(VeilleItem.date_pub.desc().nulls_last(), VeilleItem.created_at.desc()).limit(min(limit, 300))
    lignes = (await db.execute(q)).all()
    return {"items": [_serialiser_item(it, source, l) for it, source, l in lignes], "nb": len(lignes)}


@router.post("/dossiers/veille/{item_id}/lu", tags=["Dossiers"])
async def marquer_item_lu(item_id: str, body: ItemLu, db: AsyncSession = Depends(get_db),
                          qui=Depends(personne_veille)) -> dict:
    """Lu / non lu POUR LA PERSONNE connectée : les autres gardent leur propre état."""
    it = await _get_item(db, item_id)
    await lectures.marquer(db, _uid(qui), it, body.lu)
    await db.commit()
    return {"id": item_id, "lu": body.lu}


@router.post("/dossiers/{ref}/veille/lu-tout", tags=["Dossiers"])
async def marquer_tout_lu(ref: str, db: AsyncSession = Depends(get_db), qui=Depends(personne_veille)) -> dict:
    """Marque lus, pour la personne connectée, tous les articles qu'elle n'avait pas lus."""
    d = await _get_dossier(db, ref)
    marques = await lectures.marquer_tout(db, _uid(qui), d.id)
    await db.commit()
    return {"marques": marques}


# ─── Abonnements : qui suit quelle veille (plan-veille-thematique, D4) ──────────

@router.get("/dossiers/veille/abonnements", tags=["Dossiers"])
async def lister_mes_abonnements(db: AsyncSession = Depends(get_db), qui=Depends(personne_veille)) -> dict:
    """Les veilles que suit la personne connectée, avec ses articles à lire."""
    qui = _exiger(qui)
    return {"abonnements": await lectures.mes_abonnements(db, qui.id)}


# ─── « Ma veille » : les articles de toutes mes veilles suivies (plan-veille-thematique, étape 4) ──

async def _mes_veilles(db: AsyncSession, uid: uuid.UUID, veille: str | None) -> tuple[list[dict], list[dict]]:
    """(toutes mes veilles suivies, celles retenues par le filtre). Filtre sur une veille non suivie : 404."""
    toutes = await lectures.mes_abonnements(db, uid)
    if not veille:
        return toutes, toutes
    retenues = [a for a in toutes if a["slug"] == veille]
    if not retenues:
        raise HTTPException(status_code=404, detail="Vous ne suivez pas cette veille.")
    return toutes, retenues


@router.get("/dossiers/veille/moi", tags=["Dossiers"])
async def ma_veille(veille: str | None = None, non_lus: bool = False, limit: int = 100,
                    db: AsyncSession = Depends(get_db), qui=Depends(personne_veille)) -> dict:
    """Articles des veilles que JE suis (une seule avec `veille=<slug>`), récents d'abord, avec le nom de la
    veille et du flux. `veilles` : toutes mes veilles suivies et leurs articles à lire (pour le filtre)."""
    qui = _exiger(qui)
    toutes, retenues = await _mes_veilles(db, qui.id, veille)
    ids = [uuid.UUID(a["dossier_id"]) for a in retenues]
    items: list[dict] = []
    if ids:
        lu = lectures.lu_effectif(qui.id)
        q = lectures.joindre(
            select(VeilleItem, FluxRss.titre, DossierThematique.slug, DossierThematique.titre, lu)
            .join(FluxRss, VeilleItem.flux_id == FluxRss.id)
            .join(DossierThematique, VeilleItem.dossier_id == DossierThematique.id), qui.id,
        ).where(VeilleItem.dossier_id.in_(ids), VeilleItem.promu.is_(False))
        if non_lus:
            q = q.where(lu.is_(False))
        q = q.order_by(VeilleItem.date_pub.desc().nulls_last(), VeilleItem.created_at.desc()).limit(min(limit, 300))
        items = [_serialiser_item(it, source, l) | {"veille_slug": slug, "veille_titre": titre}
                 for it, source, slug, titre, l in (await db.execute(q)).all()]
    return {"veilles": toutes, "items": items, "nb": len(items),
            "non_lus": sum(a["non_lus"] for a in retenues)}


@router.post("/dossiers/veille/moi/lu-tout", tags=["Dossiers"])
async def ma_veille_tout_lu(veille: str | None = None, db: AsyncSession = Depends(get_db),
                            qui=Depends(personne_veille)) -> dict:
    """Marque lus, pour moi, les articles de mes veilles suivies (ou de la seule veille filtrée)."""
    qui = _exiger(qui)
    _, retenues = await _mes_veilles(db, qui.id, veille)
    marques = 0
    for a in retenues:
        marques += await lectures.marquer_tout(db, qui.id, uuid.UUID(a["dossier_id"]))
    await db.commit()
    return {"marques": marques}


@router.post("/dossiers/{ref}/veille/abonnement", tags=["Dossiers"])
async def suivre_veille(ref: str, db: AsyncSession = Depends(get_db), qui=Depends(personne_veille)) -> dict:
    """Suivre la veille de ce dossier (idempotent)."""
    qui = _exiger(qui)
    d = await _get_dossier(db, ref)
    cree = await lectures.abonner(db, qui.id, d.id)
    await db.commit()
    if cree:
        log.info("Veille suivie", dossier=d.slug, personne=str(qui.id))
    return {"abonne": True}


@router.delete("/dossiers/{ref}/veille/abonnement", tags=["Dossiers"])
async def ne_plus_suivre_veille(ref: str, db: AsyncSession = Depends(get_db), qui=Depends(personne_veille)) -> dict:
    """Ne plus suivre la veille de ce dossier (ses articles lus le restent)."""
    qui = _exiger(qui)
    d = await _get_dossier(db, ref)
    await lectures.desabonner(db, qui.id, d.id)
    await db.commit()
    return {"abonne": False}


@router.delete("/dossiers/veille/{item_id}", tags=["Dossiers"])
async def supprimer_item(item_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    it = await _get_item(db, item_id)
    await db.delete(it)
    await db.commit()
    return {"message": "Item retiré de la veille"}


@router.post("/dossiers/veille/{item_id}/promouvoir", status_code=201, tags=["Dossiers"])
async def promouvoir_item(item_id: str, body: PromouvoirIn, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Transforme un item de veille en RESSOURCE permanente du dossier, puis marque l'item
    comme promu (il quitte la liste de veille). Idempotent : si une ressource de même
    URL/titre existe déjà, on ne duplique pas — l'item est simplement marqué promu.
    """
    it = await _get_item(db, item_id)
    dossier_id = it.dossier_id

    existantes = {
        _cle_ressource(r.titre, r.url)
        for r in (await db.execute(
            select(Ressource).where(Ressource.dossier_id == dossier_id)
        )).scalars().all()
    }
    deja = _cle_ressource(it.titre, it.url) in existantes
    if not deja:
        position = ((await db.execute(
            select(func.max(Ressource.position)).where(Ressource.dossier_id == dossier_id)
        )).scalar() or 0) + 1
        db.add(Ressource(
            dossier_id=dossier_id, position=position, titre=it.titre, url=it.url,
            type=(body.type or "article"), auteur=it.auteur, note=it.resume,
            groupe=body.groupe, tags=[], langue="fr",
        ))
    it.promu = True
    it.lu = True
    await db.commit()
    log.info("Item de veille promu en ressource", item=item_id, deja_present=deja)
    return {"promu": True, "deja_present": deja}
