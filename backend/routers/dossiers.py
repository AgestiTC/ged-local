"""
Router Dossiers thématiques — /api/dossiers
===========================================
Veille documentaire par sujet : un **dossier** regroupe des **ressources externes**
(podcasts, chaînes, documentaires, livres, articles, études, associations) décrites
par leur URL, leur type et une note expliquant ce qu'elles apportent.

Un dossier peut être créé à vide, ou installé depuis un **seed** livré avec
l'application (`POST /dossiers/seed/{cle}`, idempotent — voir `services/dossier_seed`).

Le dossier est adressable par UUID **ou par slug** : `/dossiers/devenir-parent`
fonctionne comme `/dossiers/<uuid>`, ce qui rend les URLs du front lisibles.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from logger import get_logger
from models.dossier import DossierThematique, Ressource
from services import modeles_externes
from services.dossier_seed import SEEDS, installer_seed, seed_nb_ressources, _cle_ressource
from services.dossier_import import parser_ressources
from services.dossier_resume import resumer_ressource
from services.ollama_service import ErreurGeco
from utils.erreurs import motif
from services.dossiers_thematiques import get_dossier as _get_dossier, slugifier


log = get_logger(__name__)
router = APIRouter()


# Liste de référence des types — sert au front (filtres, icônes) et documente le modèle.
# Volontairement sans contrainte CHECK en base : ajouter un type ne demande pas de migration.
TYPES_RESSOURCE = [
    "podcast", "chaine", "video", "documentaire", "emission", "film", "serie",
    "livre", "bd", "article", "etude", "rapport", "association", "prompt",
]


class DossierIn(BaseModel):
    titre: str = Field(min_length=1)
    slug: str | None = None          # dérivé du titre si absent
    description: str | None = None
    parent: str | None = None        # UUID ou slug du dossier parent (→ sous-dossier). null = racine.


class DossierPatch(BaseModel):
    titre: str | None = Field(default=None, min_length=1)
    description: str | None = None
    # Capacités du dossier — ex. {"emploi-domicile": {"profil": "aide_domicile"}}. Modifiable
    # sur N'IMPORTE quel dossier : c'est ce qui rend le mécanisme générique plutôt que réservé
    # à « Devenir parent ».
    modules: dict | None = None


class RessourceIn(BaseModel):
    titre: str = Field(min_length=1)
    flux_url: str | None = None
    auteur: str | None = None
    type: str = "article"
    url: str | None = None
    langue: str = "fr"
    groupe: str | None = None
    note: str | None = None
    contenu: str | None = None
    tags: list[str] = Field(default_factory=list)
    favori: bool = False
    active: bool = True


class RessourcePatch(BaseModel):
    titre: str | None = Field(default=None, min_length=1)
    resume_ia: str | None = None
    flux_url: str | None = None
    auteur: str | None = None
    type: str | None = None
    url: str | None = None
    langue: str | None = None
    groupe: str | None = None
    note: str | None = None
    contenu: str | None = None
    tags: list[str] | None = None
    favori: bool | None = None
    active: bool | None = None
    position: int | None = None


def _resume_dossier(d: DossierThematique, nb: int = 0, nb_sous: int = 0) -> dict:
    return {
        "id": str(d.id), "titre": d.titre, "slug": d.slug,
        "description": d.description, "origine": d.origine,
        "parent_id": str(d.parent_id) if d.parent_id else None,
        "nb_ressources": nb,
        "nb_sous_dossiers": nb_sous,
        # Capacités : ce qui décide des onglets supplémentaires côté front.
        "modules": d.modules or {},
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
    }


def _serialiser_ressource(r: Ressource) -> dict:
    return {
        "id": str(r.id), "dossier_id": str(r.dossier_id),
        "titre": r.titre, "auteur": r.auteur, "type": r.type, "url": r.url,
        "langue": r.langue, "groupe": r.groupe, "note": r.note, "contenu": r.contenu,
        "resume_ia": r.resume_ia, "flux_url": r.flux_url,
        "tags": r.tags or [], "position": r.position,
        "favori": r.favori, "active": r.active,
    }


async def _get_ressource(db: AsyncSession, rid: str) -> Ressource:
    try:
        r = await db.get(Ressource, uuid.UUID(rid))
    except ValueError:
        raise HTTPException(status_code=400, detail="ID invalide")
    if not r:
        raise HTTPException(status_code=404, detail="Ressource introuvable")
    return r


# ─── Métadonnées ──────────────────────────────────────────────────────────────

@router.get("/dossiers/types", tags=["Dossiers"])
async def types_disponibles() -> dict:
    """Types de ressource reconnus + seeds installables (alimente les filtres du front)."""
    return {
        "types": TYPES_RESSOURCE,
        "seeds": [{"cle": k, "titre": v["titre"], "nb": seed_nb_ressources(v),
                   "hierarchique": bool(v.get("sous_dossiers"))} for k, v in SEEDS.items()],
    }


# ─── Dossiers ─────────────────────────────────────────────────────────────────

async def _comptes_ressources(db: AsyncSession) -> dict:
    """{dossier_id: nb ressources actives} en un seul GROUP BY."""
    return dict((await db.execute(
        select(Ressource.dossier_id, func.count())
        .where(Ressource.active.is_(True))
        .group_by(Ressource.dossier_id)
    )).all())


async def _comptes_sous_dossiers(db: AsyncSession) -> dict:
    """{parent_id: nb sous-dossiers} en un seul GROUP BY."""
    return dict((await db.execute(
        select(DossierThematique.parent_id, func.count())
        .where(DossierThematique.parent_id.is_not(None))
        .group_by(DossierThematique.parent_id)
    )).all())


@router.get("/dossiers", tags=["Dossiers"])
async def lister(db: AsyncSession = Depends(get_db)) -> dict:
    """Liste des dossiers RACINES (les sous-dossiers s'ouvrent depuis leur parent),
    chacun avec son nombre de ressources actives et de sous-dossiers."""
    dossiers = (await db.execute(
        select(DossierThematique)
        .where(DossierThematique.parent_id.is_(None))
        .order_by(DossierThematique.created_at.desc())
    )).scalars().all()

    comptes = await _comptes_ressources(db)
    sous = await _comptes_sous_dossiers(db)
    return {"dossiers": [_resume_dossier(d, comptes.get(d.id, 0), sous.get(d.id, 0)) for d in dossiers]}


@router.post("/dossiers", status_code=201, tags=["Dossiers"])
async def creer(body: DossierIn, db: AsyncSession = Depends(get_db)) -> dict:
    slug = slugifier(body.slug or body.titre)
    # Sous-dossier : on résout le parent (UUID ou slug) et on place la nouvelle entrée en fin de fratrie.
    parent_id = None
    position = 0
    if body.parent:
        parent = await _get_dossier(db, body.parent)
        parent_id = parent.id
        position = ((await db.execute(
            select(func.max(DossierThematique.position)).where(DossierThematique.parent_id == parent_id)
        )).scalar() or 0) + 1
    d = DossierThematique(titre=body.titre, slug=slug, description=body.description,
                          origine="manuel", parent_id=parent_id, position=position)
    db.add(d)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail=f"Un dossier utilise déjà le slug « {slug} »")
    await db.refresh(d)
    log.info("Dossier thématique créé", titre=body.titre, slug=slug, sous_dossier=bool(parent_id))
    return _resume_dossier(d)


@router.get("/dossiers/{ref}", tags=["Dossiers"])
async def detail(ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Dossier + toutes ses ressources, ordonnées par position.

    Le filtrage (type, langue, tag, recherche) se fait côté client : un dossier de
    veille reste de l'ordre de la centaine d'entrées, inutile de payer un aller-retour
    réseau à chaque clic sur un filtre.
    """
    d = await _get_dossier(db, ref)
    ressources = (await db.execute(
        select(Ressource)
        .where(Ressource.dossier_id == d.id)
        .order_by(Ressource.position, Ressource.titre)
    )).scalars().all()

    # Ordre d'apparition des groupes = celui de la liste (stable, pas alphabétique) :
    # il porte une progression voulue, pas un classement.
    groupes: list[str] = []
    for r in ressources:
        g = r.groupe or "Sans groupe"
        if g not in groupes:
            groupes.append(g)

    # Fil d'Ariane : le parent (le cas échéant), pour remonter d'un sous-dossier.
    parent = None
    if d.parent_id:
        p = await db.get(DossierThematique, d.parent_id)
        if p:
            parent = {"id": str(p.id), "titre": p.titre, "slug": p.slug}

    # Sous-dossiers (enfants directs), ordonnés par position → chacun avec son compte de ressources.
    enfants = (await db.execute(
        select(DossierThematique)
        .where(DossierThematique.parent_id == d.id)
        .order_by(DossierThematique.position, DossierThematique.titre)
    )).scalars().all()
    comptes = await _comptes_ressources(db) if enfants else {}
    sous_comptes = await _comptes_sous_dossiers(db) if enfants else {}

    return {
        **_resume_dossier(d, sum(1 for r in ressources if r.active), len(enfants)),
        "parent": parent,
        "sous_dossiers": [_resume_dossier(e, comptes.get(e.id, 0), sous_comptes.get(e.id, 0)) for e in enfants],
        "groupes": groupes,
        "ressources": [_serialiser_ressource(r) for r in ressources],
    }


@router.patch("/dossiers/{ref}", tags=["Dossiers"])
async def modifier(ref: str, body: DossierPatch, db: AsyncSession = Depends(get_db)) -> dict:
    d = await _get_dossier(db, ref)
    for champ, valeur in body.model_dump(exclude_unset=True).items():
        setattr(d, champ, valeur)
    await db.commit()
    await db.refresh(d)
    return _resume_dossier(d)


@router.delete("/dossiers/{ref}", tags=["Dossiers"])
async def supprimer(ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    d = await _get_dossier(db, ref)
    titre = d.titre
    # Compte des sous-dossiers (supprimés en cascade par la FK) pour informer l'utilisateur.
    nb_sous = (await db.execute(
        select(func.count()).select_from(DossierThematique).where(DossierThematique.parent_id == d.id)
    )).scalar() or 0
    # Suppression explicite des ressources du dossier lui-même (l'ORM ne connaît pas le CASCADE) ;
    # les sous-dossiers et LEURS ressources partent via `ON DELETE CASCADE` au `db.delete(d)`.
    await db.execute(delete(Ressource).where(Ressource.dossier_id == d.id))
    await db.delete(d)
    await db.commit()
    log.info("Dossier thématique supprimé", titre=titre, sous_dossiers_supprimes=nb_sous)
    suffixe = f" (et ses {nb_sous} sous-dossier{'s' if nb_sous > 1 else ''})" if nb_sous else ""
    return {"message": f"Dossier « {titre} » supprimé{suffixe}"}


# ─── Ressources ───────────────────────────────────────────────────────────────

@router.post("/dossiers/{ref}/ressources", status_code=201, tags=["Dossiers"])
async def ajouter_ressource(ref: str, body: RessourceIn, db: AsyncSession = Depends(get_db)) -> dict:
    d = await _get_dossier(db, ref)
    # Nouvelle entrée en fin de son groupe.
    position = ((await db.execute(
        select(func.max(Ressource.position)).where(Ressource.dossier_id == d.id)
    )).scalar() or 0) + 1

    r = Ressource(dossier_id=d.id, position=position, **body.model_dump())
    db.add(r)
    await db.commit()
    await db.refresh(r)
    log.info("Ressource ajoutée", dossier=d.slug, titre=body.titre, type=body.type)
    return _serialiser_ressource(r)


@router.patch("/dossiers/ressources/{rid}", tags=["Dossiers"])
async def modifier_ressource(rid: str, body: RessourcePatch, db: AsyncSession = Depends(get_db)) -> dict:
    r = await _get_ressource(db, rid)
    for champ, valeur in body.model_dump(exclude_unset=True).items():
        setattr(r, champ, valeur)
    await db.commit()
    await db.refresh(r)
    return _serialiser_ressource(r)


@router.post("/dossiers/ressources/{rid}/resume", tags=["Dossiers"])
async def resumer(rid: str, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Propose un résumé (IA LOCALE) pour la ressource, et **le conserve**.

    Il est écrit dans `resume_ia`, PAS dans `note` : la note reste ce que l'utilisateur
    assume, le résumé est une proposition qu'il garde, corrige ou promeut. Le persister
    évite de refaire tourner le modèle à chaque rechargement de page pour retrouver un
    texte qu'on avait déjà sous les yeux.
    """
    r = await _get_ressource(db, rid)
    try:
        resume = await resumer_ressource(r)
    except Exception as e:  # noqa: BLE001 — IA locale peut être injoignable
        raise HTTPException(status_code=502, detail=f"Résumé impossible (IA locale ?) : {e}")
    r.resume_ia = resume
    await db.commit()
    return {"resume": resume}


@router.post("/dossiers/ressources/{rid}/chercher-flux", tags=["Dossiers"])
async def chercher_flux_ressource(rid: str, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Retrouve l'adresse du flux RSS d'un podcast à partir de son nom — **sortie Internet.**

    On connaît le nom d'une émission, rarement l'URL de son flux. Sans cette route, il faut
    aller la chercher à la main dans un navigateur : c'est faisable, mais assez pénible pour
    qu'on colle à la place un lien Spotify ou Deezer — qui n'est pas un flux et échoue à la
    lecture. C'est exactement ce qui est arrivé à « La Matrescence » chez nous.

    POST pour la même raison qu'`episodes` : un appel sortant ne doit pas pouvoir partir d'un
    préchargement. **Ce qui sort : le titre du podcast et son auteur, rien d'autre.** Aucun
    document, aucun tag, aucun identifiant. Rien n'est écrit en base ici — l'utilisateur
    choisit lui-même le bon candidat, car plusieurs émissions portent le même nom.
    """
    from services import podcast_index

    r = await _get_ressource(db, rid)
    try:
        candidats = await podcast_index.chercher(r.titre, r.auteur)
    except Exception as e:  # noqa: BLE001 — annuaire injoignable, quota, format : même issue
        raise HTTPException(status_code=502, detail=f"Annuaire de podcasts injoignable : {e}")

    return {
        "terme": " ".join(x for x in (r.titre, r.auteur) if x).strip(),
        "candidats": candidats,
        # L'URL déjà en base est-elle une page de plateforme ? Le dire ici évite de laisser
        # croire à un flux valide qui n'échouera qu'au moment de lire les épisodes.
        "actuel_suspect": podcast_index.ressemble_a_une_page(r.flux_url or ""),
    }


@router.post("/dossiers/ressources/{rid}/episodes", tags=["Dossiers"])
async def episodes_ressource(rid: str, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Épisodes d'un podcast, lus dans son flux — **sortie réseau, sur action explicite**.

    En POST et non en GET, délibérément : ce n'est pas une lecture de notre base, c'est un
    appel sortant vers l'éditeur du podcast. Le distinguer d'un GET évite qu'un préchargement
    ou un navigateur trop serviable le déclenche tout seul, et le range dans la même famille
    que « Rafraîchir la veille ».

    Ce qui sort : **l'URL du flux, rien d'autre.** Aucun document, aucun tag, aucun nom.
    Ce qui rentre : la liste des épisodes et l'adresse de leur audio — c'est cette adresse
    qu'on enverra ensuite à une enceinte.
    """
    r = await _get_ressource(db, rid)
    if not r.flux_url:
        raise HTTPException(
            status_code=400,
            detail="Cette ressource n'a pas d'URL de flux. Renseigne-la pour lister ses épisodes.",
        )

    from services.rss_service import fetch_flux
    try:
        # Tout le catalogue, pas les 40 derniers : l'utilisateur peut vouloir reprendre une
        # émission depuis le début, et un tri « du plus ancien » appliqué à un extrait des
        # plus récents donnerait un ordre juste sur une sélection fausse.
        titre_flux, items = await fetch_flux(r.flux_url, max_items=500)
    except Exception as e:  # noqa: BLE001 — flux mort, DNS, format illisible : tout se dit pareil
        raise HTTPException(status_code=502, detail=f"Flux injoignable ou illisible : {e}")

    # Seuls les items PORTANT un audio : un flux mixte (articles + épisodes) ne doit pas
    # proposer de « diffuser » une page web.
    episodes = [
        {
            "titre": it["titre"],
            "date_pub": it["date_pub"].isoformat() if it.get("date_pub") else None,
            "duree": it.get("duree"),
            "audio_url": it["audio_url"],
            "audio_type": it.get("audio_type"),
            "audio_octets": it.get("audio_octets") or 0,
            "page": it.get("url"),
        }
        for it in items if it.get("audio_url")
    ]
    log.info("Épisodes lus", ressource=str(r.id), flux=r.flux_url, episodes=len(episodes))
    return {"titre_flux": titre_flux, "episodes": episodes, "sans_audio": len(items) - len(episodes)}


class DeplacerIn(BaseModel):
    dossier: str = Field(description="UUID ou slug du dossier de destination")


class DeplacerGroupeIn(BaseModel):
    groupe: str = Field(min_length=1, description="Nom de la section (« Sans groupe » = ressources sans groupe)")
    dossier: str = Field(description="UUID ou slug du dossier de destination")


SANS_GROUPE = "Sans groupe"   # libellé affiché pour `groupe` NULL ou vide (voir `detail`)


async def _racine(db: AsyncSession, d: DossierThematique) -> DossierThematique:
    """Remonte jusqu'à la racine de l'arbre de `d`."""
    root = d
    while root.parent_id:
        parent = await db.get(DossierThematique, root.parent_id)
        if not parent:
            break
        root = parent
    return root


async def _meme_famille(db: AsyncSession, a: DossierThematique, b: DossierThematique) -> bool:
    """`a` et `b` appartiennent-ils au même arbre (même racine) ? Règle de `cibles-deplacement`."""
    return (await _racine(db, a)).id == (await _racine(db, b)).id


async def _destination_famille(db: AsyncSession, source: DossierThematique, ref: str) -> DossierThematique:
    """Destination d'un déplacement : même famille que `source` et différente d'elle, sinon 422."""
    cible = await _get_dossier(db, ref)
    if cible.id == source.id:
        raise HTTPException(status_code=422, detail="La destination est le dossier d'origine.")
    if not await _meme_famille(db, source, cible):
        raise HTTPException(status_code=422,
                            detail=f"« {cible.titre} » n'est pas dans la même famille de dossiers.")
    return cible


@router.get("/dossiers/{ref}/cibles-deplacement", tags=["Dossiers"])
async def cibles_deplacement(ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Dossiers vers lesquels une ressource de `ref` peut être déplacée = toute la « famille »
    (le dossier racine + tous ses descendants), sauf `ref` lui-même. Chaque entrée porte sa
    profondeur pour un affichage indenté côté UI.
    """
    d = await _get_dossier(db, ref)
    root = await _racine(db, d)
    # Table de petite taille : on charge tout et on reconstruit l'arbre en mémoire.
    tous = (await db.execute(select(DossierThematique))).scalars().all()
    enfants: dict = {}
    for x in tous:
        enfants.setdefault(x.parent_id, []).append(x)
    for lst in enfants.values():
        lst.sort(key=lambda e: (e.position, e.titre or ""))

    cibles: list[dict] = []

    def _descendre(noeud, profondeur: int) -> None:
        if noeud.id != d.id:   # on ne se propose pas soi-même comme destination
            cibles.append({"id": str(noeud.id), "titre": noeud.titre, "slug": noeud.slug,
                           "profondeur": profondeur})
        for enfant in enfants.get(noeud.id, []):
            _descendre(enfant, profondeur + 1)

    _descendre(root, 0)
    return {"cibles": cibles}


@router.post("/dossiers/ressources/{rid}/deplacer", tags=["Dossiers"])
async def deplacer_ressource(rid: str, body: DeplacerIn, db: AsyncSession = Depends(get_db)) -> dict:
    """Déplace une ressource vers un autre dossier (placée en fin de destination). Le groupe est
    conservé tel quel (libre à l'utilisateur de le réajuster ensuite)."""
    r = await _get_ressource(db, rid)
    cible = await _get_dossier(db, body.dossier)
    if r.dossier_id == cible.id:
        return _serialiser_ressource(r)
    # Même famille seulement (ce que propose `cibles-deplacement`) : la route l'acceptait sans contrôle.
    source = await db.get(DossierThematique, r.dossier_id)
    if source is not None and not await _meme_famille(db, source, cible):
        raise HTTPException(status_code=422,
                            detail=f"« {cible.titre} » n'est pas dans la même famille de dossiers.")
    position = ((await db.execute(
        select(func.max(Ressource.position)).where(Ressource.dossier_id == cible.id)
    )).scalar() or 0) + 1
    ancien = r.dossier_id
    r.dossier_id = cible.id
    r.position = position
    await db.commit()
    await db.refresh(r)
    log.info("Ressource déplacée", ressource=rid, de=str(ancien), vers=cible.slug)
    return _serialiser_ressource(r)


@router.post("/dossiers/{ref}/groupes/deplacer", tags=["Dossiers"])
async def deplacer_groupe(ref: str, body: DeplacerGroupeIn, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Déplace TOUTE une section (`groupe`) de `ref` vers un autre dossier de la même famille — ex.
    « Enfant sourd » du dossier « 0-1 an » vers son sous-dossier « Langue des signes ».

    Toutes les ressources de la section partent, **archivées comprises** (sinon elles resteraient
    seules dans une section devenue invisible), dans leur ordre, en fin de destination. Le nom de
    section est **conservé** : elle réapparaît telle quelle dans la destination. « Sans groupe »
    désigne les ressources sans section. Une seule transaction.
    """
    d = await _get_dossier(db, ref)
    cible = await _destination_famille(db, d, body.dossier)
    nom = body.groupe.strip()
    if nom == SANS_GROUPE:
        filtre = Ressource.groupe.is_(None) | (func.trim(Ressource.groupe) == "")
    else:
        filtre = func.trim(Ressource.groupe) == nom
    ressources = (await db.execute(
        select(Ressource).where(Ressource.dossier_id == d.id, filtre)
        .order_by(Ressource.position, Ressource.titre)
    )).scalars().all()
    if not ressources:
        raise HTTPException(status_code=404, detail=f"Aucune ressource dans la section « {nom} ».")

    position = (await db.execute(
        select(func.max(Ressource.position)).where(Ressource.dossier_id == cible.id)
    )).scalar() or 0
    for r in ressources:
        position += 1
        r.dossier_id = cible.id
        r.position = position
    await db.commit()
    log.info("Section déplacée", groupe=nom, de=d.slug, vers=cible.slug, nb=len(ressources))
    return {"deplacees": len(ressources), "groupe": nom,
            "destination": {"id": str(cible.id), "slug": cible.slug, "titre": cible.titre}}


@router.delete("/dossiers/ressources/{rid}", tags=["Dossiers"])
async def supprimer_ressource(rid: str, db: AsyncSession = Depends(get_db)) -> dict:
    r = await _get_ressource(db, rid)
    titre = r.titre
    await db.delete(r)
    await db.commit()
    return {"message": f"Ressource « {titre} » supprimée"}


# ─── Import IA (coller une réponse d'IA web → ressources structurées) ──────────

class ImportParse(BaseModel):
    texte: str = Field(min_length=1, description="Réponse d'IA web collée (tableau markdown…)")
    model: str | None = Field(default=None,
                              description="Modèle explicite ; vide = « Auto » (suit le bouton IA LOCAL / IA GECO)")


def _cause(e: BaseException) -> BaseException:
    """La vraie cause d'un `RetryError` de tenacity (sinon « RetryError[<Future …>] » s'affiche à l'écran)."""
    dernier = getattr(e, "last_attempt", None)
    try:
        return (dernier.exception() if dernier is not None else None) or e
    except Exception:  # noqa: BLE001 — tentative non terminée : on garde l'exception reçue
        return e


class ImportRessources(BaseModel):
    ressources: list[RessourceIn] = Field(min_length=1)
    # Dossier de la même famille (typiquement un sous-dossier) où créer les ressources NOUVELLES.
    # Absent = le dossier de la route. Le dédoublonnage et la complétion portent sur les deux.
    destination: str | None = Field(default=None,
                                    description="UUID ou slug du dossier où ranger les nouvelles ressources")


@router.post("/dossiers/importer/parse", tags=["Dossiers"])
async def importer_parse(body: ImportParse) -> dict:
    """
    Analyse le texte collé → APERÇU de ressources. Ne crée rien en base. L'IA ne fait qu'EXTRAIRE
    (jamais inventer, surtout les URL).

    Geste INTERACTIF : le modèle suit le bouton IA LOCAL / IA GECO (`resoudre_modele_interactif`,
    même « Auto » que l'assistant). En mode GECO (administrateur), le texte collé part chez GECO,
    sortie ouverte et journalisée ; sinon tout reste local, comme avant.
    """
    resolu = await modeles_externes.resoudre_modele_interactif(body.model, "enrichissement")
    try:
        with resolu.sortie("/api/dossiers/importer/parse"):
            ressources = await parser_ressources(body.texte, modeles_externes.modele_a_envoyer(resolu))
    except ErreurGeco as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except Exception as e:  # noqa: BLE001 — l'IA peut être injoignable
        lieu = "IA GECO" if resolu.est_geco else "IA locale"
        log.warning("Import IA — analyse échouée", lieu=lieu, erreur=repr(e))
        raise HTTPException(status_code=502, detail=f"Analyse impossible : {lieu} injoignable ({motif(_cause(e))}).")
    return {"ressources": ressources, "nb": len(ressources)}


@router.post("/dossiers/{ref}/ressources/import", status_code=201, tags=["Dossiers"])
async def importer_ressources(ref: str, body: ImportRessources, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Ajoute EN MASSE les ressources validées dans le dossier — et **complète** celles qui
    existent déjà sans URL.

    Idempotent : une entrée dont l'URL (sinon le titre) existe déjà est ignorée.

    **La complétion est le point important.** Avant, un import qui rapportait l'URL d'une
    ressource déjà présente la voyait ignorée par le dédoublonnage : impossible de réparer les
    73 ressources sans lien de « Devenir parent » autrement qu'à la main, une par une. Quand un
    titre correspond à une ressource **dépourvue d'URL**, on renseigne son lien au lieu de la
    jeter.

    ⚠️ **On ne remplace JAMAIS une valeur existante.** Auteur et note ne sont complétés que
    s'ils sont vides. Ce qui a été saisi à la main prime sur ce que rapporte une IA — sans quoi
    un import écraserait silencieusement un travail de curation.
    """
    d = await _get_dossier(db, ref)
    # Où créer les NOUVELLES : la destination (même famille) si elle est donnée, sinon `ref`.
    dest = d if not body.destination else await _get_dossier(db, body.destination)
    if dest.id != d.id and not await _meme_famille(db, d, dest):
        raise HTTPException(status_code=422,
                            detail=f"« {dest.titre} » n'est pas dans la même famille de dossiers.")
    # Dédoublonnage et complétion sur les DEUX dossiers : une ressource du parent sans URL doit être
    # complétée même quand on range les nouvelles dans un sous-dossier.
    presentes = (await db.execute(
        select(Ressource).where(Ressource.dossier_id.in_({d.id, dest.id}))
    )).scalars().all()

    existantes = {_cle_ressource(r.titre, r.url) for r in presentes}
    # Index des ressources À COMPLÉTER : celles qui n'ont pas d'URL, par titre normalisé.
    a_completer = {r.titre.strip().lower(): r for r in presentes if not r.url}

    position = ((await db.execute(
        select(func.max(Ressource.position)).where(Ressource.dossier_id == dest.id)
    )).scalar() or 0)
    ajoutees = completees = 0
    for item in body.ressources:
        if _cle_ressource(item.titre, item.url) in existantes:
            continue

        cible = a_completer.get(item.titre.strip().lower())
        if cible is not None and item.url:
            cible.url = item.url
            if not cible.auteur and item.auteur:
                cible.auteur = item.auteur
            if not cible.note and item.note:
                cible.note = item.note
            existantes.add(_cle_ressource(cible.titre, cible.url))
            del a_completer[item.titre.strip().lower()]
            completees += 1
            continue

        position += 1
        db.add(Ressource(dossier_id=dest.id, position=position, **item.model_dump()))
        existantes.add(_cle_ressource(item.titre, item.url))
        ajoutees += 1

    await db.commit()
    log.info("Import IA — ressources traitées", dossier=d.slug, destination=dest.slug, ajoutees=ajoutees,
             completees=completees, recus=len(body.ressources))
    reponse = {
        "ajoutees": ajoutees,
        "completees": completees,
        "ignorees": len(body.ressources) - ajoutees - completees,
    }
    if body.destination:   # réponse inchangée pour les appelants d'avant
        reponse["destination"] = {"id": str(dest.id), "slug": dest.slug, "titre": dest.titre}
    return reponse


# ─── Seeds ────────────────────────────────────────────────────────────────────

@router.post("/dossiers/seed/{cle}", tags=["Dossiers"])
async def installer(cle: str, db: AsyncSession = Depends(get_db)) -> dict:
    """
    Installe le dossier pré-rempli `cle` (ex. `devenir-parent`).

    Idempotent : relancé sur un dossier existant, n'ajoute que les ressources absentes.
    Les entrées modifiées ou supprimées à la main ne sont pas restaurées.
    """
    try:
        return await installer_seed(db, cle)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Seed « {cle} » inconnu")
