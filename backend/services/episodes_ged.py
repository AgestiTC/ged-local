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
- **Chercher** : par les mots tout de suite, par le sens une fois indexé ; même gate que les documents (sauf un titre
  qui porte tous les mots cherchés : toujours gardé),
  plafonné à `LIMITE` (un podcast à 1 000 épisodes ne doit pas noyer les fichiers).
"""
from __future__ import annotations

import hashlib
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

from sqlalchemy import bindparam, delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.dossier import DossierThematique, Ressource
from models.episode_podcast import EpisodePodcast, VecteurEpisode
from services import pertinence
from services.ressources_ged import _ids, _mots, _sans_accents, ids_famille, url_http

log = get_logger(__name__)

LIMITE = 5        # épisodes montrés au plus à côté des documents
CANDIDATS = 40
PAQUET = 25       # épisodes vectorisés puis écrits ensemble ; la pause est relue entre deux paquets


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

MAX_TITRE = 500


async def enregistrer(db: AsyncSession, ressource_id: uuid.UUID, items: list[dict]) -> dict:
    """
    Garde les épisodes AUDIO d'un flux lu. Un épisode déjà connu (même `guid`) est mis à jour (titre,
    audio, date de dernière lecture), jamais dupliqué ; un épisode disparu du flux est gardé. Ne commite pas.
    """
    existants = list((await db.execute(
        select(EpisodePodcast).where(EpisodePodcast.ressource_id == ressource_id))).scalars())
    connus = {e.guid: e for e in existants}
    # Un éditeur qui régénère ses guid ne doit pas dédoubler tout le catalogue : même audio = même épisode.
    par_audio = {e.audio_url: e for e in existants}
    vu = _maintenant()
    nouveaux = mis_a_jour = 0
    vus: set[str] = set()
    for it in items:
        audio = url_http(it.get("audio_url"))
        guid = (it.get("guid") or audio or "").strip()[:MAX_TITRE]
        if not audio or not guid or guid in vus or audio in vus:
            continue
        vus.update((guid, audio))
        champs = {"titre": (it.get("titre") or "(sans titre)").strip()[:MAX_TITRE] or "(sans titre)",
                  "date_pub": it.get("date_pub"), "duree": it.get("duree"), "audio_url": audio,
                  "audio_type": (it.get("audio_type") or None) and str(it["audio_type"])[:100],
                  "page_url": url_http(it.get("url") or it.get("page")), "vu_le": vu}
        ep = connus.get(guid) or par_audio.get(audio)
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
    from services.rss_service import MAX_EPISODES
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
        # Une écriture qui échoue (lecture concurrente du même podcast → contrainte d'unicité) ne coûte
        # que CE flux : les suivants sont lus, et l'erreur est dite.
        try:
            async with session_factory() as db:
                if await db.get(Ressource, rid) is None:
                    continue
                res = await enregistrer(db, rid, items)
                await db.commit()
        except Exception as e:  # noqa: BLE001
            log.warning("Épisodes non gardés", ressource=str(rid), erreur=str(e) or type(e).__name__)
            erreurs.append({"titre": titre, "erreur": "épisodes non gardés (lecture simultanée ?) — relancer"})
            continue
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
                # Sans préfixe Matryoshka, l'épisode serait compté « indexé » mais jamais trouvé
                # (la recherche filtre `embedding_small IS NOT NULL`) ni recalculé : on ne l'écrit pas.
                if petit is not None:
                    calcules.append((eid, t, petit, modele))
        async with session_factory() as db:
            presents = set((await db.execute(
                select(EpisodePodcast.id).where(EpisodePodcast.id.in_([c[0] for c in calcules]))
            )).scalars()) if calcules else set()
            calcules = [c for c in calcules if c[0] in presents]
            ecrits = 0
            # Un SAVEPOINT par épisode : si une autre indexation (dossier parent et sous-dossier lancés
            # ensemble) a écrit le même vecteur entre-temps, seule cette ligne cède, pas le paquet.
            for eid, t, petit, modele in calcules:
                try:
                    async with db.begin_nested():
                        await db.execute(delete(VecteurEpisode).where(VecteurEpisode.episode_id == eid))
                        db.add(VecteurEpisode(episode_id=eid, empreinte=empreinte(t), embedding_small=petit,
                                              modele=modele or _modele()))
                    ecrits += 1
                except IntegrityError:
                    pass
            await db.commit()
        faits += ecrits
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

async def _par_les_mots(q: str, db: AsyncSession, dossiers: list[uuid.UUID] | None = None,
                        un_mot: bool = False) -> dict[uuid.UUID, float]:
    if db.get_bind().dialect.name == "postgresql":
        tsq = "replace(plainto_tsquery('french', :q)::text, ' & ', ' | ')::tsquery" if un_mot else "plainto_tsquery('french', :q)"
        filtre = "AND e.ressource_id IN (SELECT id FROM ressources WHERE dossier_id IN :dossiers)" if dossiers is not None else ""
        stmt = text(f"""
            SELECT e.id, ts_rank(to_tsvector('french', e.titre), {tsq}) AS score
            FROM episodes_podcast e
            WHERE to_tsvector('french', e.titre) @@ {tsq} {filtre}
            ORDER BY score DESC, e.date_pub DESC NULLS LAST LIMIT :limit
        """)
        params = {"q": q, "limit": CANDIDATS}
        if dossiers is not None:
            if not dossiers:
                return {}
            stmt = stmt.bindparams(bindparam("dossiers", expanding=True))
            params["dossiers"] = list(dossiers)
        return {_ids(i): float(s) for i, s in (await db.execute(stmt, params)).all()}
    mots = _mots(q)
    if not mots:
        return {}
    requete = select(EpisodePodcast)
    if dossiers is not None:
        requete = requete.join(Ressource, Ressource.id == EpisodePodcast.ressource_id).where(
            Ressource.dossier_id.in_(list(dossiers)))
    trouves: dict[uuid.UUID, float] = {}
    for e in (await db.execute(requete)).scalars():
        n = sum(m in _sans_accents(e.titre) for m in mots)
        if n == len(mots) or (un_mot and n):
            trouves[e.id] = float(n)
    return trouves


async def _par_le_sens(q: str, db: AsyncSession, dossiers: list[uuid.UUID] | None = None,
                       aussi: set[uuid.UUID] | frozenset = frozenset()) -> dict[uuid.UUID, float] | None:
    """Comme `ressources_ged._par_le_sens` : top par le sens + cosinus des trouvés par les mots ; None = pas mesuré."""
    if db.get_bind().dialect.name != "postgresql":
        return None
    from services.search_service import embed_query
    from utils.vectors import matryoshka_prefix
    vecteur = await embed_query(q)
    petit = matryoshka_prefix(vecteur) if vecteur else None
    if petit is None:
        return None
    qs = "[" + ",".join(str(v) for v in petit) + "]"
    filtre = ("AND v.episode_id IN (SELECT e.id FROM episodes_podcast e JOIN ressources r ON r.id = e.ressource_id "
              "WHERE r.dossier_id IN :dossiers)") if dossiers is not None else ""
    stmt = text(f"""
        SELECT v.episode_id, (v.embedding_small <=> CAST(:qs AS vector)) AS dist
        FROM vecteurs_episodes v WHERE v.embedding_small IS NOT NULL {filtre}
        ORDER BY dist LIMIT :limit
    """)
    params = {"qs": qs, "limit": CANDIDATS}
    if dossiers is not None:
        if not dossiers:
            return {}
        stmt = stmt.bindparams(bindparam("dossiers", expanding=True))
        params["dossiers"] = list(dossiers)
    res = {_ids(i): 1.0 - float(d) for i, d in (await db.execute(stmt, params)).all()}
    manquants = [i for i in aussi if i not in res]
    if manquants:
        rows = (await db.execute(text("""
            SELECT episode_id, (embedding_small <=> CAST(:qs AS vector)) AS dist
            FROM vecteurs_episodes WHERE embedding_small IS NOT NULL AND episode_id IN :ids
        """).bindparams(bindparam("ids", expanding=True)), {"qs": qs, "ids": manquants})).all()
        res.update({_ids(i): 1.0 - float(d) for i, d in rows})
    return res


async def rechercher_episodes(q: str, db: AsyncSession, *, inclure_non_pertinents: bool = False,
                              par_le_sens: bool = True, limite: int = LIMITE,
                              dossiers: list[uuid.UUID] | None = None, mesure: dict | None = None,
                              un_mot: bool = False) -> list[dict]:
    """Les épisodes gardés qui répondent à `q`, au même gate que les documents (cf. rechercher_ressources)."""
    lexical = await _par_les_mots(q, db, dossiers, un_mot)
    sens_ou_rien = await _par_le_sens(q, db, dossiers, aussi=set(lexical)) if par_le_sens else None
    if mesure is not None:
        mesure["sens"] = sens_ou_rien is not None
    sens = sens_ou_rien or {}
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
        # Un titre d'épisode qui porte TOUS les mots cherchés est gardé quelle que soit la mesure de
        # sens : sur un texte aussi court (« Émission — titre »), le cosinus tombe sous le seuil des
        # documents alors que le titre dit exactement la question (« charge mentale » : 6 titres, 0 montré).
        # Pas en `un_mot` : là un seul mot suffit à être trouvé, et le seuil reste le garde-fou.
        if not pertinent and e.id in lexical and not un_mot:
            pertinent, etiquette = True, pertinence.MOYENNE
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
            "audio_url": url_http(e.audio_url),
            "page_url": url_http(e.page_url),
            "pertinence": round(cos * 100) if cos is not None else None,
            "pertinent": pertinent,
            "etiquette": etiquette,
            "_cle": (not pertinent, -(cos if cos is not None else 0.0), -lexical.get(e.id, 0.0), date or ""),
        })
    resultats.sort(key=lambda x: x["_cle"])
    for x in resultats:
        del x["_cle"]
    return resultats[:limite]


async def indexation_en_attente(db: AsyncSession, dossier_id: uuid.UUID) -> str | None:
    """Une indexation d'épisodes de ce dossier déjà EN ATTENTE (pas celle qui tourne) → son id."""
    from models.job import Job
    for job in (await db.execute(select(Job).where(Job.type == "dossier_episodes_indexer",
                                                   Job.statut == "pending"))).scalars():
        if (job.parametres or {}).get("dossier_id") == str(dossier_id):
            return str(job.id)
    return None
