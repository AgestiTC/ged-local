"""
Les épisodes de podcast dans la recherche de la GED — plan GED-dossiers, lot 2
==============================================================================
- **Lire** les flux d'un dossier (tâche `dossier_episodes`, sortie réseau confirmée à l'écran : seule
  l'URL de chaque flux sort, par `rss_service.fetch_flux` et sa garde SSRF) et **garder** les épisodes
  (`episodes_podcast`, dédup par `guid`). Jamais de relecture automatique (plan §2).
- **Indexer** leurs titres (tâche `dossier_episodes_indexer`, un LOT : classe GPU, la Pause IA et la
  plage de nuit le retiennent). Le texte indexé est « Émission — titre » pour que le contexte survive à
  un résultat isolé (plan §3). La description de l'épisode n'est PAS indexée : trop de pavés de
  sponsors identiques d'un épisode à l'autre (plan §2).
- **Chercher** : par les mots tout de suite, par le sens une fois indexé ; même gate que les documents,
  plafonné à `LIMITE` (un podcast à 500 épisodes ne doit pas noyer les fichiers).
"""
from __future__ import annotations

import hashlib
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.dossier import DossierThematique, Ressource
from models.episode_podcast import EpisodePodcast, VecteurEpisode
from services import pertinence
from services.ressources_ged import _mots, _sans_accents, ids_famille

log = get_logger(__name__)

LIMITE = 5        # épisodes montrés au plus à côté des documents
CANDIDATS = 40
PAQUET = 25       # épisodes vectorisés puis écrits ensemble ; la pause est relue entre deux paquets
MAX_EPISODES = 500  # par flux, comme la lecture d'un podcast à l'écran


def texte_episode(emission: str, titre: str) -> str:
    return f"{emission} — {titre}"


def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def _modele() -> str:
    from services import runtime_config
    return runtime_config.modele_embeddings() or ""


def _maintenant() -> datetime:
    return datetime.now(tz=timezone.utc)


# ── Lire et garder ────────────────────────────────────────────────────────────────────────────

async def enregistrer(db: AsyncSession, ressource_id: uuid.UUID, items: list[dict]) -> dict:
    """
    Garde les épisodes AUDIO d'un flux lu. Un épisode déjà connu (même `guid`) est mis à jour (titre,
    audio, date de dernière lecture), jamais dupliqué ; un épisode disparu du flux est gardé. Ne commite pas.
    """
    connus = {e.guid: e for e in (await db.execute(
        select(EpisodePodcast).where(EpisodePodcast.ressource_id == ressource_id))).scalars()}
    vu = _maintenant()
    nouveaux = mis_a_jour = 0
    vus: set[str] = set()
    for it in items:
        guid = (it.get("guid") or it.get("audio_url") or "").strip()
        if not it.get("audio_url") or not guid or guid in vus:
            continue
        vus.add(guid)
        champs = {"titre": (it.get("titre") or "(sans titre)").strip(), "date_pub": it.get("date_pub"),
                  "duree": it.get("duree"), "audio_url": it["audio_url"], "audio_type": it.get("audio_type"),
                  "page_url": it.get("url") or it.get("page"), "vu_le": vu}
        ep = connus.get(guid)
        if ep is None:
            db.add(EpisodePodcast(ressource_id=ressource_id, guid=guid, **champs))
            nouveaux += 1
        else:
            for k, v in champs.items():
                setattr(ep, k, v)
            mis_a_jour += 1
    await db.flush()
    return {"nouveaux": nouveaux, "mis_a_jour": mis_a_jour}


async def _podcasts(db: AsyncSession, dossier_id: uuid.UUID) -> list[Ressource]:
    ids = await ids_famille(db, dossier_id)
    return list((await db.execute(
        select(Ressource).where(Ressource.dossier_id.in_(ids), Ressource.type == "podcast",
                                Ressource.active.is_(True)).order_by(Ressource.titre)
    )).scalars())


async def lire_flux_dossier(dossier_id: uuid.UUID, session_factory: Callable, fetch: Callable | None = None,
                            report: Callable[[int, str], Awaitable[None]] | None = None,
                            annule: Callable[[], bool] = lambda: False) -> dict:
    """Lit le flux de chaque podcast actif de la famille qui en a un ; un flux en erreur n'arrête pas les autres."""
    if fetch is None:
        from services.rss_service import fetch_flux as fetch
    async with session_factory() as db:
        podcasts = [(r.id, r.titre, r.flux_url) for r in await _podcasts(db, dossier_id)]
    avec = [p for p in podcasts if p[2]]
    sans_flux = [t for _, t, u in podcasts if not u]
    lus, nouveaux, erreurs = 0, 0, []
    for n, (rid, titre, url) in enumerate(avec, start=1):
        if annule():
            break
        try:
            _titre_flux, items = await fetch(url, max_items=MAX_EPISODES)
        except Exception as e:  # noqa: BLE001 — flux mort, DNS, format, adresse interne refusée : tout se dit pareil
            erreurs.append({"titre": titre, "erreur": str(e) or type(e).__name__})
            continue
        async with session_factory() as db:
            if await db.get(Ressource, rid) is None:
                continue
            res = await enregistrer(db, rid, items)
            await db.commit()
        lus += 1
        nouveaux += res["nouveaux"]
        if report:
            await report(min(95, 5 + int(90 * n / len(avec))), f"{n} / {len(avec)} flux lus")
    resultat = {"podcasts": len(podcasts), "lus": lus, "nouveaux": nouveaux, "erreurs": erreurs,
                "sans_flux": sans_flux}
    log.info("Flux du dossier lus", dossier=str(dossier_id), podcasts=len(podcasts), lus=lus,
             nouveaux=nouveaux, erreurs=len(erreurs), sans_flux=len(sans_flux))
    return resultat


# ── Indexer ───────────────────────────────────────────────────────────────────────────────────

async def _a_indexer(db: AsyncSession, dossier_id: uuid.UUID) -> list[tuple[uuid.UUID, str]]:
    ids = await ids_famille(db, dossier_id)
    rows = (await db.execute(
        select(EpisodePodcast.id, EpisodePodcast.titre, Ressource.titre, VecteurEpisode.empreinte,
               VecteurEpisode.modele)
        .join(Ressource, Ressource.id == EpisodePodcast.ressource_id)
        .outerjoin(VecteurEpisode, VecteurEpisode.episode_id == EpisodePodcast.id)
        .where(Ressource.dossier_id.in_(ids))
        .order_by(EpisodePodcast.date_pub.desc().nullslast())
    )).all()
    modele = _modele()
    a_faire = []
    for eid, titre, emission, emp, mod in rows:
        t = texte_episode(emission, titre)
        if (emp, mod) != (empreinte(t), modele):
            a_faire.append((eid, t))
    return a_faire


async def indexer_episodes(dossier_id: uuid.UUID, service, session_factory: Callable,
                           report: Callable[[int, str], Awaitable[None]] | None = None,
                           annule: Callable[[], bool] = lambda: False,
                           retenu: Callable[[], bool] = lambda: False) -> dict:
    """
    Vectorise, par paquets, les titres d'épisodes nouveaux ou modifiés. Entre deux paquets, `retenu()`
    (Pause IA, hors plage de nuit) arrête PROPREMENT : ce qui est fait reste fait, le reste attend la
    prochaine tâche. Un épisode supprimé entre-temps est ignoré.
    """
    async with session_factory() as db:
        a_faire = await _a_indexer(db, dossier_id)
    faits, arret = 0, None
    for debut in range(0, len(a_faire), PAQUET):
        if annule():
            arret = "annule"
            break
        if retenu():
            arret = "pause"
            break
        paquet = a_faire[debut:debut + PAQUET]
        calcules = []
        for eid, t in paquet:
            lignes = await service.calculer(t)
            if lignes:
                _i, _m, _v, petit, modele = lignes[0]
                calcules.append((eid, t, petit, modele))
        async with session_factory() as db:
            presents = set((await db.execute(
                select(EpisodePodcast.id).where(EpisodePodcast.id.in_([c[0] for c in calcules]))
            )).scalars()) if calcules else set()
            calcules = [c for c in calcules if c[0] in presents]
            if calcules:
                await db.execute(delete(VecteurEpisode).where(VecteurEpisode.episode_id.in_([c[0] for c in calcules])))
                for eid, t, petit, modele in calcules:
                    db.add(VecteurEpisode(episode_id=eid, empreinte=empreinte(t), embedding_small=petit,
                                          modele=modele or _modele()))
                await db.commit()
        faits += len(calcules)
        if report:
            await report(min(99, 2 + int(97 * (debut + len(paquet)) / len(a_faire))),
                         f"{debut + len(paquet)} / {len(a_faire)} épisodes indexés")
    resultat = {"a_indexer": len(a_faire), "indexes": faits, "reste": len(a_faire) - faits, "arret": arret}
    log.info("Épisodes indexés", dossier=str(dossier_id), **resultat)
    return resultat


# ── État ──────────────────────────────────────────────────────────────────────────────────────

async def etat(db: AsyncSession, dossier_id: uuid.UUID) -> dict:
    """Ce que l'écran doit dire avant le clic : combien de podcasts ont un flux, et l'âge de l'index."""
    podcasts = await _podcasts(db, dossier_id)
    rids = [r.id for r in podcasts]
    episodes = indexes = 0
    derniere = None
    if rids:
        episodes, derniere = (await db.execute(
            select(func.count(EpisodePodcast.id), func.max(EpisodePodcast.vu_le))
            .where(EpisodePodcast.ressource_id.in_(rids)))).one()
        modele = _modele()
        rows = (await db.execute(
            select(EpisodePodcast.titre, Ressource.titre, VecteurEpisode.empreinte, VecteurEpisode.modele)
            .join(Ressource, Ressource.id == EpisodePodcast.ressource_id)
            .join(VecteurEpisode, VecteurEpisode.episode_id == EpisodePodcast.id)
            .where(EpisodePodcast.ressource_id.in_(rids)))).all()
        indexes = sum(1 for t, em, emp, mod in rows if (emp, mod) == (empreinte(texte_episode(em, t)), modele))
    return {
        "podcasts": len(podcasts),
        "avec_flux": sum(1 for r in podcasts if r.flux_url),
        "sans_flux": [r.titre for r in podcasts if not r.flux_url],
        "episodes": int(episodes or 0),
        "indexes": indexes,
        "derniere_lecture": derniere.isoformat() if derniere else None,
    }


# ── Recherche ─────────────────────────────────────────────────────────────────────────────────

def _uuid(v) -> uuid.UUID:
    return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))


async def _par_les_mots(q: str, db: AsyncSession) -> dict[uuid.UUID, float]:
    if db.get_bind().dialect.name == "postgresql":
        rows = (await db.execute(text("""
            SELECT e.id, ts_rank(to_tsvector('french', e.titre), plainto_tsquery('french', :q)) AS score
            FROM episodes_podcast e
            WHERE to_tsvector('french', e.titre) @@ plainto_tsquery('french', :q)
            ORDER BY score DESC, e.date_pub DESC NULLS LAST LIMIT :limit
        """), {"q": q, "limit": CANDIDATS})).all()
        return {_uuid(i): float(s) for i, s in rows}
    mots = _mots(q)
    if not mots:
        return {}
    trouves: dict[uuid.UUID, float] = {}
    for e in (await db.execute(select(EpisodePodcast))).scalars():
        if all(m in _sans_accents(e.titre) for m in mots):
            trouves[e.id] = float(len(mots))
    return trouves


async def _par_le_sens(q: str, db: AsyncSession) -> dict[uuid.UUID, float]:
    if db.get_bind().dialect.name != "postgresql":
        return {}
    from services.search_service import embed_query
    from utils.vectors import matryoshka_prefix
    vecteur = await embed_query(q)
    petit = matryoshka_prefix(vecteur) if vecteur else None
    if petit is None:
        return {}
    qs = "[" + ",".join(str(v) for v in petit) + "]"
    rows = (await db.execute(text("""
        SELECT episode_id, (embedding_small <=> CAST(:qs AS vector)) AS dist
        FROM vecteurs_episodes WHERE embedding_small IS NOT NULL
        ORDER BY dist LIMIT :limit
    """), {"qs": qs, "limit": CANDIDATS})).all()
    return {_uuid(i): 1.0 - float(d) for i, d in rows}


async def rechercher_episodes(q: str, db: AsyncSession, *, inclure_non_pertinents: bool = False,
                              par_le_sens: bool = True, limite: int = LIMITE) -> list[dict]:
    """Les épisodes gardés qui répondent à `q`, au même gate que les documents."""
    lexical = await _par_les_mots(q, db)
    sens = await _par_le_sens(q, db) if par_le_sens else {}
    candidats = set(lexical) | set(sens)
    if not candidats:
        return []
    haut, bas = pertinence.seuils()
    nb_termes = pertinence.compter_termes(q)
    lignes = (await db.execute(
        select(EpisodePodcast, Ressource, DossierThematique)
        .join(Ressource, Ressource.id == EpisodePodcast.ressource_id)
        .join(DossierThematique, DossierThematique.id == Ressource.dossier_id)
        .where(EpisodePodcast.id.in_(list(candidats)))
    )).all()
    resultats = []
    for e, r, d in lignes:
        cos = sens.get(e.id)
        pertinent, etiquette = pertinence.evaluer(cos, e.id in lexical, haut, bas, nb_termes)
        if not (pertinent or inclure_non_pertinents):
            continue
        date = e.date_pub.isoformat() if e.date_pub else None
        resultats.append({
            "type_resultat": "episode",
            "id": str(e.id),
            "titre": e.titre,
            "emission": r.titre,
            "ressource_id": str(r.id),
            "dossier": {"id": str(d.id), "titre": d.titre, "slug": d.slug},
            "date_pub": date,
            "duree": e.duree,
            "audio_url": e.audio_url,
            "page_url": e.page_url,
            "pertinence": round(cos * 100) if cos is not None else None,
            "pertinent": pertinent,
            "etiquette": etiquette,
            "_cle": (not pertinent, -(cos if cos is not None else 0.0), -lexical.get(e.id, 0.0), date or ""),
        })
    resultats.sort(key=lambda x: x["_cle"])
    for x in resultats:
        del x["_cle"]
    return resultats[:limite]
