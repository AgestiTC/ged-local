"""
Router Nouveautés, Découvrir et Veille de lycostorrent — /api/medias (administrateur seulement, interdit aux jetons)
===================================================================================================================
Étape 7b du plan docs/plan-integration-lycostorrent-seedmover.md. Même protection que /api/medias/* (services/acces.py).

  GET  /medias/nouveautes/modules                      les modules activés chez lycostorrent
  GET  /medias/nouveautes/{module}                     leurs derniers torrents groupés par release
  POST /medias/nouveautes/envoi                        envoie UN torrent (module + identifiant) au client torrent
  GET  /medias/decouvrir/{movies|tv}                   la grille TMDB de lycostorrent
  GET  /medias/decouvrir/detail/{movie|tv}/{tmdb_id}   la fiche d'un titre
  GET  /medias/decouvrir/torrents/{movie|tv}/{tmdb_id} ses torrents
  POST /medias/decouvrir/envoi                         envoie UN de ces torrents
  GET  /medias/veille                                  les veilles et leurs propositions
  POST /medias/veille/{id}/verifier | /pause | /reprise
  POST /medias/veille/propositions/{id}/envoi          envoie une proposition (lycostorrent relit lui-même le lien)

Lire les Nouveautés, Découvrir (grille, fiche, torrents) et les veilles = lire des CACHES et des listes de lycostorrent :
pas de confirmation Internet. Exception NON distinguable d'ici : la grille Découvrir, quand lycostorrent n'a pas encore
son cache, interroge TMDB lui-même (la réponse le dit après coup : `en_cache`). Sont confirmés à l'écran (D3) : vérifier
une veille et envoyer un torrent ou une proposition. Matothèque n'envoie RIEN d'elle-même (D4) : chaque envoi est un clic.
Rien n'est gardé en mémoire (uvicorn --workers 2) : le navigateur désigne un torrent par un identifiant que le serveur
recalcule sur une lecture fraîche (`catalogue.identifiant`) ; le lien ne le traverse jamais.
"""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from services.erreurs_metier import ErreurMetier, Introuvable, Conflit
from services.medias_recherche import appel, catalogue, client, possession, resultats
from services.medias_recherche.appel import DestinationIn, IdSimple, confier_au_client

log = get_logger(__name__)
router = APIRouter(prefix="/medias")

TypeMedia = Literal["movie", "tv"]
IdTmdb = Annotated[int, Path(ge=1, le=2_000_000_000)]
IdLyco = Annotated[int, Path(ge=1, le=2_000_000_000)]
Identifiant = Annotated[str, Field(min_length=1, max_length=200)]


def _refuser_lien(brut: dict) -> str:
    """Le lien d'envoi d'un torrent BRUT retrouvé chez lycostorrent, ou une réponse HTTP lisible."""
    if catalogue.est_adulte(brut):
        raise ErreurMetier("Envoi refusé : Matothèque n'envoie pas de contenu pour adultes.", 422)
    lien = str(brut.get("download") or "").strip()
    if not resultats.lien_valide(lien):
        raise ErreurMetier("Ce torrent n'a pas de lien d'envoi utilisable.", 422)
    return lien


# ─── Nouveautés ──────────────────────────────────────────────────────────────────────────────────

@router.get("/nouveautes/modules")
async def modules(db: AsyncSession = Depends(get_db)) -> dict:
    liste = await appel.agir(db, "nouveautes-modules", lambda lyco: lyco.modules())
    return {"modules": [{"id": str(m["id"])[:50], "label": str(m.get("label") or m["id"])[:100],
                         "media_type": m.get("media_type") if m.get("media_type") in ("movie", "tv") else None}
                        for m in liste if m.get("id") is not None and str(m["id"]).replace("_", "").replace("-", "").isalnum()]}


@router.get("/nouveautes/{module}")
async def nouveautes(module: IdSimple, db: AsyncSession = Depends(get_db)) -> dict:
    """Les derniers torrents d'un module : un CACHE de lycostorrent, pas de sortie Internet."""
    brut = await appel.agir(db, "nouveautes", lambda lyco: lyco.nouveautes(module))
    type_module = {"movies": "movie", "tv": "tv", "shows": "tv"}.get(module)
    p, etat = await appel.possedes_et_etat(db)
    groupes = [g for g in (catalogue.groupe(x, type_module, p) for x in brut["groups"][:catalogue.GROUPES_MAX]) if g]
    erreurs = [str(e.get("tracker") or "")[:100] for e in (brut.get("errors") or []) if isinstance(e, dict) and e.get("tracker")]
    return {"groupes": groupes, "trackers_en_erreur": erreurs, "plex": etat}


class EnvoiNouveauteIn(DestinationIn):
    module: IdSimple
    guid: Identifiant


@router.post("/nouveautes/envoi")
async def envoyer_nouveaute(body: EnvoiNouveauteIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Envoie un torrent des Nouveautés au client torrent (téléchargement depuis Internet : confirmé à l'écran, D3).
    Le torrent est retrouvé sur une lecture fraîche chez lycostorrent ; le lien ne vient jamais du navigateur."""
    async def agir(lyco: client.ClientLyco) -> str:
        brut = await lyco.nouveautes(body.module)
        t = catalogue.retrouver_dans_groupes(brut["groups"], body.guid)
        if t is None:
            raise Introuvable("Torrent introuvable dans les Nouveautés : elles ont changé, recharge-les.")
        return await confier_au_client(lyco, _refuser_lien(t), body.client_id, body.categorie)
    nom = await appel.agir(db, "nouveautes-envoi", agir)
    log.info("lycostorrent : torrent des Nouveautés envoyé", module=body.module, client_id=body.client_id)
    return {"envoye": True, "client": nom[:100]}


# ─── Découvrir ───────────────────────────────────────────────────────────────────────────────────

@router.get("/decouvrir/detail/{media_type}/{tmdb_id}")
async def detail(media_type: TypeMedia, tmdb_id: IdTmdb, db: AsyncSession = Depends(get_db)) -> dict:
    """La fiche d'un titre. Chez lycostorrent, c'est un appel à TMDB : la page le dit (lecture à la demande d'un clic)."""
    brut = await appel.agir(db, "decouvrir-detail", lambda lyco: lyco.decouvrir_detail(media_type, tmdb_id))
    p, _ = await appel.possedes_et_etat(db)
    f = catalogue.fiche(brut, media_type, p)
    if f is None:
        raise Introuvable("Titre introuvable.")
    return {"fiche": f}


@router.get("/decouvrir/torrents/{media_type}/{tmdb_id}")
async def torrents_decouvrir(media_type: TypeMedia, tmdb_id: IdTmdb, db: AsyncSession = Depends(get_db)) -> dict:
    brut = await appel.agir(db, "decouvrir-torrents", lambda lyco: lyco.decouvrir_torrents(media_type, tmdb_id))
    p, _ = await appel.possedes_et_etat(db)
    liste = [t for t in (catalogue.torrent(x) for x in brut[:catalogue.TORRENTS_PAR_GROUPE_MAX * 2]) if t]
    liste = liste[:catalogue.TORRENTS_PAR_GROUPE_MAX]
    if p is not None:
        for t in liste:
            t["possede_type"] = possession.trouver(t["titre"], p)
            t["deja_possede"] = t["possede_type"] is not None
    return {"torrents": liste}


@router.get("/decouvrir/{categorie}")
async def grille(categorie: Literal["movies", "tv"], db: AsyncSession = Depends(get_db)) -> dict:
    brut, en_cache = await appel.agir(db, "decouvrir", lambda lyco: lyco.decouvrir(categorie))
    type_media = "movie" if categorie == "movies" else "tv"
    p, etat = await appel.possedes_et_etat(db)
    cartes = [c for c in (catalogue.carte(x, type_media, p) for x in brut[:catalogue.GROUPES_MAX]) if c]
    return {"items": cartes, "en_cache": en_cache, "plex": etat}


class EnvoiDecouvrirIn(DestinationIn):
    media_type: TypeMedia
    tmdb_id: Annotated[int, Field(ge=1, le=2_000_000_000)]
    guid: Identifiant


@router.post("/decouvrir/envoi")
async def envoyer_decouvrir(body: EnvoiDecouvrirIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Envoie un torrent d'un titre de Découvrir (confirmé à l'écran, D3) : relu chez lycostorrent, jamais reçu d'ici."""
    async def agir(lyco: client.ClientLyco) -> str:
        t = catalogue.retrouver(await lyco.decouvrir_torrents(body.media_type, body.tmdb_id), body.guid)
        if t is None:
            raise Introuvable("Torrent introuvable pour ce titre : recharge la liste.")
        return await confier_au_client(lyco, _refuser_lien(t), body.client_id, body.categorie)
    nom = await appel.agir(db, "decouvrir-envoi", agir)
    log.info("lycostorrent : torrent de Découvrir envoyé", client_id=body.client_id)
    return {"envoye": True, "client": nom[:100]}


# ─── Veille ──────────────────────────────────────────────────────────────────────────────────────
# Créer ou modifier une veille se fait dans lycostorrent (bouton « Ouvrir lycostorrent » à l'écran) : D4.

@router.get("/veille")
async def veilles(db: AsyncSession = Depends(get_db)) -> dict:
    brut = await appel.agir(db, "veille", lambda lyco: lyco.veilles())
    p, etat = await appel.possedes_et_etat(db)
    return {"veilles": [v for v in (catalogue.veille(x, p) for x in brut[:100]) if v], "plex": etat}


async def _veille_agir(db: AsyncSession, quoi: str, fn, *, liberer_session: bool = False):
    """Comme `appel.agir`, mais une veille inconnue est un 404 lisible, et une vérification trop longue un 504 (et non un
    502 : lycostorrent répond ou travaille encore)."""
    async def enrobe(lyco: client.ClientLyco):
        refus: ErreurMetier | None = None
        try:
            return await fn(lyco)
        except client.IntrouvableLyco as e:
            refus = Introuvable(str(e))
        except client.VerificationLongue as e:
            refus = ErreurMetier(str(e), 504)
        raise refus
    return await appel.agir(db, quoi, enrobe, liberer_session=liberer_session)


@router.post("/veille/{wid}/verifier")
async def verifier(wid: IdLyco, db: AsyncSession = Depends(get_db)) -> dict:
    """Vérifier maintenant : lycostorrent interroge ses trackers sur Internet, et ne répond qu'à la fin (parfois
    longtemps). Confirmé à l'écran (D3). Rien n'est envoyé : une trouvaille devient une PROPOSITION."""
    d = await _veille_agir(db, "veille-verifier", lambda lyco: lyco.verifier_veille(wid), liberer_session=True)
    log.info("lycostorrent : veille vérifiée", occupe=bool(d.get("busy")), trouve=bool(d.get("found")))
    return {"occupe": bool(d.get("busy")), "trouve": bool(d.get("found"))}


@router.post("/veille/{wid}/pause")
async def mettre_en_pause(wid: IdLyco, db: AsyncSession = Depends(get_db)) -> dict:
    return {"statut": await _veille_agir(db, "veille-pause", lambda lyco: lyco.changer_veille(wid, True))}


@router.post("/veille/{wid}/reprise")
async def reprendre(wid: IdLyco, db: AsyncSession = Depends(get_db)) -> dict:
    return {"statut": await _veille_agir(db, "veille-reprise", lambda lyco: lyco.changer_veille(wid, False))}


@router.post("/veille/propositions/{mid}/envoi")
async def envoyer_proposition(mid: IdLyco, body: DestinationIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Envoie une proposition de veille au client torrent (confirmé à l'écran, D3). Lycostorrent relit lui-même le lien :
    Matothèque n'en voit jamais la forme. Déjà envoyée = 409."""
    async def agir(lyco: client.ClientLyco) -> str:
        refus: ErreurMetier | None = None
        try:
            return await lyco.envoyer_proposition(mid, body.client_id, body.categorie)
        except client.DejaEnvoyee as e:
            refus = Conflit(str(e))
        except client.IntrouvableLyco as e:
            refus = Introuvable(str(e))
        except client.ClientIntrouvable as e:
            refus = Introuvable(str(e))
        except (client.EnvoiRefuse, client.EnvoiIncertain) as e:
            refus = ErreurMetier(str(e), 502)
        raise refus
    nom = await appel.agir(db, "veille-envoi", agir)
    log.info("lycostorrent : proposition de veille envoyée", client_id=body.client_id)
    return {"envoye": True, "client": nom[:100]}
