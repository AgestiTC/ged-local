"""
Rangement — la musique, côté base (plan `docs/plan-rangement-musique.md`, 06/12/2026).

Lit les étiquettes déjà en base, écrit les propositions (`plan_albums`), les transforme une fois acceptées en
propositions VALIDÉES du plan (`par = "musique"`) qu'un lot de Rangement déplacera (aperçu, annulation). Rien
n'est déplacé ici, rien n'est jamais effacé : une copie va dans `_Copies musique`, sur le même partage.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.document import Document
from models.job import Job
from models.plan_classement import PlanAlbum, PlanProposition
from services.ollama_service import avec_usage
from services.rangement import musique, musique_plex
from services.rangement.depot import Connu, Depot, Emplacement, chemin_enfant
from services.rangement.musique import Piste, Proposee
from services.rangement.musique_plex import Index
from utils.sql_like import commence_par

log = get_logger(__name__)

PAR = "musique"
#: Les lignes de `plan_albums` qui sont à la musique (les livres audio ont les leurs : `livres_plan.TYPES`).
TYPES = ("album", "copie")
#: Dossiers décrits à l'IA par appel, et pistes citées par dossier.
PAQUET_IA = 15
PISTES_CITEES = 6

ProposeurMusique = Callable[[str], Awaitable[dict]]


class MusiqueRefus(ValueError):
    """Une action impossible, avec un message montrable."""


def base_de(emp: Emplacement) -> str | None:
    return musique.base_de(emp.partage, emp.sous_dossier) if emp.est_smb else None


# --------------------------------------------------------------------------- #
# Lecture                                                                       #
# --------------------------------------------------------------------------- #
def _audio(prefixe: str):
    return (commence_par(Document.chemin, prefixe), func.lower(Document.extension).in_(musique.AUDIO))


async def lire_pistes(db: AsyncSession, racine: str) -> list[Piste]:
    """Les pistes indexées sous une racine `smb://…`, avec leurs étiquettes (aucun fichier n'est relu)."""
    prefixe = racine.rstrip("/") + "/"
    m = Document.tika_metadata
    lignes = (await db.execute(select(
        Document.chemin, Document.taille_octets, Document.hash_sha256, m["xmpDM:artist"].as_string(),
        m["xmpDM:albumArtist"].as_string(), m["vorbis:albumartist"].as_string(), m["xmpDM:album"].as_string(),
        m["xmpDM:releaseDate"].as_string(),
    ).where(*_audio(prefixe)))).all()
    t = musique.texte_etiquette
    return [Piste(chemin[len(prefixe):], int(taille or 0), h or "", t(artiste), t(alb_art) or t(alb_vorbis), t(album),
                  musique.annee_de(date))
            for chemin, taille, h, artiste, alb_art, alb_vorbis, album, date in lignes]


async def _empreintes_de_la_musique(db: AsyncSession, depot: Depot) -> set[str]:
    """Les contenus présents dans `Musiques` et vus au dernier scan (référence des copies des autres partages)."""
    sortie: set[str] = set()
    for emp in await depot.emplacements(actifs_seulement=True):
        base = base_de(emp)
        if base is None:
            continue
        presents = dict(await depot.fichiers(emp.id, base))
        sortie |= {p.hash for p in await lire_pistes(db, emp.racine)
                   if p.hash and musique.sous(p.chemin, base) and presents.get(p.chemin) == p.taille}
    return sortie


async def a_de_la_musique(db: AsyncSession, emp: Emplacement) -> bool:
    if base_de(emp) is not None:
        return True
    if not emp.est_smb:
        return False
    return (await db.execute(select(Document.id).where(*_audio(emp.racine.rstrip("/") + "/")).limit(1))).first() is not None


async def tache_en_attente(db: AsyncSession, emplacement_id: int, type_: str) -> str | None:
    """Anti-empilement : la tâche de ce type qui attend déjà pour cet emplacement."""
    for jid, params in (await db.execute(select(Job.id, Job.parametres).where(
            Job.type == type_, Job.statut == "pending"))).all():
        if int((params or {}).get("emplacement_id", -1)) == emplacement_id:
            return str(jid)
    return None


# --------------------------------------------------------------------------- #
# Calcul                                                                        #
# --------------------------------------------------------------------------- #
async def analyser_emplacement(db: AsyncSession, depot: Depot, emp: Emplacement,
                               plex: Index | None = None) -> tuple[list[Proposee], musique.Analyse]:
    inventaire = dict(await depot.fichiers(emp.id, ""))
    if not inventaire:
        raise MusiqueRefus("cet emplacement n'a pas encore été scanné : lance un scan (Rangement › Carte)")
    base = base_de(emp)
    pistes = [p for p in await lire_pistes(db, emp.racine) if p.chemin in inventaire]
    if base is None:
        references = await _empreintes_de_la_musique(db, depot)
        if not references:
            raise MusiqueRefus("aucun emplacement de musique scanné pour comparer : déclare le partage « music »")
        return musique.copies(pistes, inventaire, None, references), musique.Analyse()
    if plex:
        pistes = musique_plex.completer(pistes, plex)
    copies = musique.copies(pistes, inventaire, base, set())
    a_part = {c.chemin for c in copies if c.fichiers is None}
    a_part |= {chemin_enfant(c.chemin, f) for c in copies if c.fichiers for f in c.fichiers}
    existants = [nom for nom, c in (await depot.enfants(emp.id, base)).items()
                 if c.est_dossier and not nom.startswith(("[", "_"))]
    return copies, musique.analyser(pistes, base, existants, a_part)


async def calculer(db: AsyncSession, depot: Depot, emp: Emplacement, plex: Index | None = None) -> dict:
    """Recalcule les albums et les copies d'un emplacement, d'après Plex, les étiquettes puis les noms de dossier."""
    try:
        copies, a = await analyser_emplacement(db, depot, emp, plex)
    except MusiqueRefus as exc:
        return {"statut": "ignore", "message": str(exc)}
    base = base_de(emp) or ""
    reste = 0
    for dossier, pistes in a.a_identifier:
        lu = musique.identite_du_nom(dossier, base)
        if lu is None:
            reste += 1
            continue
        p = musique.proposee_d_identite(dossier, pistes, *lu, "noms", 0.6, "d'après le nom du dossier")
        dest = musique.destination(base, p.artiste, p.album, p.annee, p.compilation)
        if dest and dest.casefold() != dossier.casefold():
            a.proposees.append(p)
    compte = await enregistrer(db, emp.id, [*copies, *a.proposees], ("plex", "etiquettes", "noms"))
    log.info("Musique : albums calculés", emplacement_id=emp.id, albums=len(a.proposees), copies=len(copies), **compte)
    return {"statut": "termine", "albums": len(a.proposees), "copies": len(copies), "en_place": a.en_place,
            "personnelles": a.personnelles, "vrac": a.vrac, "a_identifier": reste, **compte}


async def enregistrer(db: AsyncSession, emplacement_id: int, proposees: list[Proposee], sources: tuple[str, ...],
                      retirer: bool = True) -> dict:
    """Écrit les propositions. Intouchables : « ignoree », « acceptee », et l'identité corrigée à la main.
    `retirer` : les « proposee » de CES sources disparues sont retirées (pas quand le calcul a été interrompu)."""
    existantes = {x.cle: x for x in (await db.execute(
        select(PlanAlbum).where(PlanAlbum.emplacement_id == emplacement_id,
                                PlanAlbum.type.in_(TYPES)))).scalars().all()}
    compte = {"nouvelles": 0, "mises_a_jour": 0, "retirees": 0}
    maintenant = datetime.now(timezone.utc)
    vues: set[str] = set()
    for p in proposees:
        if p.cle in vues:
            continue
        vues.add(p.cle)
        x = existantes.get(p.cle)
        if x is not None and x.statut != "proposee":
            continue
        if x is None:
            x = PlanAlbum(emplacement_id=emplacement_id, cle=p.cle, type=p.type, chemin=p.chemin, statut="proposee",
                          source=p.source, corrige=False)
            db.add(x)
            compte["nouvelles"] += 1
        else:
            compte["mises_a_jour"] += 1
        x.fichiers, x.nb_pistes, x.taille, x.calcule_le = p.fichiers, p.nb_pistes, p.taille, maintenant
        if not x.corrige:
            x.artiste, x.album, x.annee, x.compilation, x.disque = p.artiste, p.album, p.annee, p.compilation, p.disque
            x.source, x.confiance, x.raison = p.source, p.confiance, p.raison
    if retirer:
        for k, x in existantes.items():
            if k not in vues and x.statut == "proposee" and x.source in sources:
                await db.delete(x)
                compte["retirees"] += 1
    await db.commit()
    return compte


async def identifier_par_ia(db: AsyncSession, depot: Depot, emp: Emplacement, ia: ProposeurMusique,
                            arret: Callable[[], bool] | None = None, plex: Index | None = None) -> dict:
    """L'IA locale, la nuit, pour les dossiers sans étiquettes dont le nom ne dit rien de sûr."""
    try:
        _, a = await analyser_emplacement(db, depot, emp, plex)
    except MusiqueRefus as exc:
        return {"statut": "ignore", "message": str(exc)}
    base = base_de(emp) or ""
    connus = {x for (x,) in (await db.execute(select(PlanAlbum.cle).where(
        PlanAlbum.emplacement_id == emp.id))).all()}
    a_voir = [(d, ps) for d, ps in a.a_identifier
              if musique.identite_du_nom(d, base) is None and f"album|{d}" not in connus]
    await db.commit()   # pas de transaction ouverte pendant les minutes de calcul de l'IA
    trouves: list[Proposee] = []
    message = None
    for i in range(0, len(a_voir), PAQUET_IA):
        if arret is not None and arret():
            message = "arrêté à la demande"
            break
        paquet = a_voir[i:i + PAQUET_IA]
        try:
            reponse = await ia(_liste_pour_ia(paquet))
        except Exception as exc:  # noqa: BLE001 — une IA indisponible arrête l'IA, pas la tâche
            log.warning("Musique : IA indisponible", emplacement_id=emp.id, erreur=str(exc))
            message = f"IA indisponible ({type(exc).__name__}) : à relancer"
            break
        for n, r in musique.lire_reponse_ia(reponse, len(paquet)).items():
            dossier, pistes = paquet[n - 1]
            dest = musique.destination(base, r["artiste"], r["album"], r["annee"], r["compilation"])
            if dest and dest.casefold() != dossier.casefold():
                trouves.append(musique.proposee_d_identite(dossier, pistes, r["artiste"], r["album"], r["annee"], "ia",
                                                           r["confiance"], r["raison"], r["compilation"]))
    compte = await enregistrer(db, emp.id, trouves, ("ia",), retirer=False)
    return {"statut": "termine", "vus": len(a_voir), "reconnus": len(trouves), **compte,
            "message": message or f"{len(trouves)} album(s) reconnu(s) sur {len(a_voir)} dossier(s)"}


def _liste_pour_ia(paquet: list[tuple[str, list[Piste]]]) -> str:
    lignes = []
    for n, (dossier, pistes) in enumerate(paquet, 1):
        noms = [p.chemin.rsplit("/", 1)[-1] for p in sorted(pistes, key=lambda p: p.chemin)[:PISTES_CITEES]]
        lignes.append(f"{n}. {dossier}\n   pistes : " + " | ".join(noms))
    return "\n".join(lignes)


@avec_usage("analyse")
async def proposer_par_ia(liste: str) -> dict:
    from services import prompts, runtime_config
    from services.ollama_service import OllamaService
    from utils.json_ia import lire_objet

    texte = await OllamaService().generate(prompts.rendre("rangement.musique", liste=liste),
                                           model=runtime_config.model_for("classement_plan"), format="json")
    return lire_objet(texte, strict=False) or {}


# --------------------------------------------------------------------------- #
# Décisions de Thomas                                                           #
# --------------------------------------------------------------------------- #
def destination_de(emp: Emplacement, x: PlanAlbum) -> str:
    """Où ira l'élément : le dossier de l'album, ou, pour une copie, le dossier de mise à l'écart."""
    if x.type == "album":
        return musique.destination(base_de(emp) or "", x.artiste, x.album, x.annee, x.compilation, x.disque)
    parent = x.chemin if x.fichiers is not None else x.chemin.rpartition("/")[0]
    return musique.joindre(musique.QUARANTAINE, parent)


def _taille(c: Connu) -> int:
    return (c.totaux[0] if c.totaux else 0) if c.est_dossier else c.taille


async def accepter(db: AsyncSession, depot: Depot, emp: Emplacement, lignes: list[PlanAlbum], par: str | None) -> dict:
    """« Accepter » : chaque ligne devient une ou plusieurs propositions VALIDÉES — l'accord vient d'être donné —
    qui attendent dans « Ranger ce qui est validé ». Une décision déjà prise ailleurs sur le même élément est gardée."""
    existantes = {p.chemin: p for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.emplacement_id == emp.id))).scalars().all()}
    compte = {"acceptees": 0, "elements": 0, "deja_decides": 0, "introuvables": 0}
    maintenant = datetime.now(timezone.utc)
    for x in lignes:
        if x.statut == "acceptee":
            continue
        dest = destination_de(emp, x)
        elements: list[tuple[str, Connu]] = []
        if x.fichiers is None:
            connu = await depot.dossier(emp.id, x.chemin)
            elements = [(x.chemin, connu)] if connu is not None else []
        else:
            enfants = await depot.enfants(emp.id, x.chemin)
            elements = [(chemin_enfant(x.chemin, f), enfants[f]) for f in x.fichiers if f in enfants]
        if not elements or not dest:
            compte["introuvables"] += 1   # bougé depuis le calcul : la ligne reste proposée
            continue
        poses = 0
        for chemin, connu in elements:
            p = existantes.get(chemin)
            if p is not None and p.par != PAR and p.statut in ("validee", "refusee"):
                compte["deja_decides"] += 1
                continue
            if p is None:
                p = existantes[chemin] = PlanProposition(emplacement_id=emp.id, chemin=chemin)
                db.add(p)
            p.est_dossier, p.taille, p.destination = connu.est_dossier, _taille(connu), dest
            p.contenu = x.type == "album" and x.fichiers is None
            p.noeud_id = p.regle_id = p.nouveau_nom = p.noms_prevus = None
            p.par, p.confiance, p.statut = PAR, x.confiance, "validee"
            p.raison = "Copie identique à mettre de côté" if x.type == "copie" else "Musique par artiste et album"
            p.valide_par, p.valide_le, p.calcule_le = par, maintenant, maintenant
            poses += 1
        if not poses:
            continue   # tout était déjà décidé ailleurs : rien n'a été accepté
        x.statut, x.decide_par, x.decide_le = "acceptee", par, maintenant
        compte["acceptees"] += 1
        compte["elements"] += poses
    await db.commit()
    return compte


async def revenir(db: AsyncSession, lignes: list[PlanAlbum]) -> dict:
    """« Reprendre » : une ligne ignorée, ou acceptée et pas encore rangée, redevient à décider."""
    compte = {"reprises": 0, "deja_rangees": 0}
    for x in lignes:
        if x.statut == "acceptee":
            chemins = [x.chemin] if x.fichiers is None else [chemin_enfant(x.chemin, f) for f in x.fichiers]
            props = (await db.execute(select(PlanProposition).where(
                PlanProposition.emplacement_id == x.emplacement_id, PlanProposition.par == PAR,
                PlanProposition.chemin.in_(chemins)))).scalars().all()
            if any(p.statut == "rangee" for p in props):
                compte["deja_rangees"] += 1   # c'est l'annulation du lot qui défait un rangement
                continue
            for p in props:
                await db.delete(p)
        x.statut, x.decide_par, x.decide_le = "proposee", None, None
        compte["reprises"] += 1
    await db.commit()
    return compte
