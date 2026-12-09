"""
Rangement — les livres audio, côté base (plan `docs/plan-livres-audio.md`, étapes 2 à 4, 09/12/2026).

Lit les chemins déjà en base, écrit les propositions dans `plan_albums` (`type` « livre » et « livre_copie »), les
transforme une fois acceptées en propositions VALIDÉES du plan (`par = "livres"`) qu'un lot de Rangement déplacera
(aperçu, annulation). L'IA locale ne vient que la nuit, pour les cas douteux (étape 3) ; la numérotation des pistes
(`par = "numeros"`) ne vise que les livres déjà rangés (étape 4). Rien n'est déplacé ici, rien n'est jamais effacé.
"""

from __future__ import annotations

import posixpath
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.document import Document
from models.plan_classement import PlanAlbum, PlanProposition
from services.ollama_service import avec_usage
from services.rangement import livres, musique, musique_plan
from services.rangement.depot import Connu, Depot, Emplacement, chemin_enfant
from services.rangement.livres import Livre
from utils.sql_like import commence_par

log = get_logger(__name__)

PAR = "livres"
PAR_NUMEROS = "numeros"
TYPES = ("livre", "livre_copie")
#: Livres décrits à l'IA par appel, pistes citées par livre, auteurs par appel.
PAQUET_IA = 12
PISTES_CITEES = 5
PAQUET_AUTEURS = 40

Proposeur = Callable[[str], Awaitable[dict]]


class LivresRefus(ValueError):
    """Une action impossible, avec un message montrable."""


def base_de(emp: Emplacement) -> str | None:
    """Où vivent les livres audio : `Livres Audio` (partage musique entier), `""` (emplacement déclaré dessus),
    None ailleurs."""
    if not emp.est_smb or musique.base_de(emp.partage, None) is None:
        return None
    sous = (emp.sous_dossier or "").strip("/")
    if not sous:
        return livres.BASE
    return "" if musique.cle(sous) == musique.cle(livres.BASE) else None


async def a_des_livres(db: AsyncSession, emp: Emplacement) -> bool:
    base = base_de(emp)
    if base is None:
        return False
    prefixe = emp.racine.rstrip("/") + "/" + (base + "/" if base else "")
    return (await db.execute(select(Document.id).where(
        commence_par(Document.chemin, prefixe), func.lower(Document.extension).in_(musique.AUDIO)).limit(1))).first() is not None


# --------------------------------------------------------------------------- #
# Calcul                                                                        #
# --------------------------------------------------------------------------- #
async def _corrections(db: AsyncSession, emplacement_id: int) -> dict[str, str]:
    """Les orthographes d'auteur corrigées par l'IA (lignes « livre_auteur ») : {nom lu: nom juste}."""
    return {x.chemin: x.artiste for x in (await db.execute(select(PlanAlbum).where(
        PlanAlbum.emplacement_id == emplacement_id, PlanAlbum.type == "livre_auteur"))).scalars() if x.artiste}


async def analyser_emplacement(db: AsyncSession, depot: Depot, emp: Emplacement
                               ) -> tuple[list[musique.Proposee], livres.Analyse]:
    base = base_de(emp)
    if base is None:
        raise LivresRefus("cet emplacement n'est pas le partage de la musique")
    inventaire = dict(await depot.fichiers(emp.id, ""))
    if not inventaire:
        raise LivresRefus("cet emplacement n'a pas encore été scanné : lance un scan (Rangement › Carte)")
    pistes = [p for p in await musique_plan.lire_pistes(db, emp.racine)
              if p.chemin in inventaire and musique.sous(p.chemin, base) and p.chemin != base]
    # D4 : une copie identique va dans `_Copies musique` ; à l'intérieur des livres, jamais un livre coupé en deux.
    copies = musique.copies(pistes, inventaire, base, set())
    for c in copies:
        c.type, c.raison = "livre_copie", "identiques à un autre exemplaire gardé"
    a_part = {c.chemin for c in copies if c.fichiers is None}
    a_part |= {chemin_enfant(c.chemin, f) for c in copies if c.fichiers for f in c.fichiers}
    dossiers: set[str] = set()
    for chemin in inventaire:
        d = posixpath.dirname(chemin)
        while d and d not in dossiers:
            dossiers.add(d)
            d = posixpath.dirname(d)
    analyse = livres.analyser(pistes, base, dossiers, a_part, await _corrections(db, emp.id))
    return copies, analyse


async def calculer(db: AsyncSession, depot: Depot, emp: Emplacement) -> dict:
    """Recalcule les livres et les copies d'un emplacement, d'après le nom des dossiers."""
    try:
        copies, a = await analyser_emplacement(db, depot, emp)
    except LivresRefus as exc:
        return {"statut": "ignore", "message": str(exc)}
    compte = await enregistrer(db, emp.id, a.livres, copies, ("noms",))
    douteux = sum(1 for x in a.livres if x.confiance < livres.DOUTEUX)
    noms, a_relire = await _pour_ia(db, emp.id)
    log.info("Livres audio calculés", emplacement_id=emp.id, livres=len(a.livres), copies=len(copies), **compte)
    return {"statut": "termine", "livres": len(a.livres), "copies": len(copies), "en_place": a.en_place,
            "recueils": a.recueils, "vrac": a.vrac, "douteux": douteux,
            "a_identifier": len(noms) + len(a_relire), **compte}


async def enregistrer(db: AsyncSession, emplacement_id: int, trouves: list[Livre], copies: list[musique.Proposee],
                      sources: tuple[str, ...]) -> dict:
    """Écrit les propositions. Intouchables : « ignoree », « acceptee », ce qui est corrigé à la main, et l'identité
    donnée par l'IA (seuls ses dossiers et ses tailles suivent). Les « proposee » disparues du calcul sont retirées
    (celles de l'IA aussi : leur dossier n'existe plus)."""
    existantes = {x.cle: x for x in (await db.execute(select(PlanAlbum).where(
        PlanAlbum.emplacement_id == emplacement_id, PlanAlbum.type.in_(TYPES)))).scalars().all()}
    compte = {"nouvelles": 0, "mises_a_jour": 0, "retirees": 0}
    maintenant = datetime.now(timezone.utc)
    vues: set[str] = set()

    def ligne(cle: str, type_: str, chemin: str, source: str) -> PlanAlbum | None:
        x = existantes.get(cle)
        premiere = cle not in vues
        vues.add(cle)
        if not premiere or (x is not None and x.statut != "proposee"):
            return None
        if x is None:
            x = existantes[cle] = PlanAlbum(emplacement_id=emplacement_id, cle=cle, type=type_, chemin=chemin,
                                            statut="proposee", source=source, corrige=False)
            db.add(x)
            compte["nouvelles"] += 1
        else:
            compte["mises_a_jour"] += 1
        x.chemin, x.calcule_le = chemin, maintenant
        return x

    for lv in trouves:
        x = ligne(lv.cle, "livre", lv.chemin, lv.source)
        if x is None:
            continue
        x.fichiers, x.disques, x.nb_pistes, x.taille = None, lv.disques, lv.nb_pistes, lv.taille
        if not x.corrige and x.source != "ia":
            x.artiste, x.album, x.cycle, x.numero = lv.auteur, lv.titre, lv.cycle, lv.numero
            x.source, x.confiance, x.raison = lv.source, lv.confiance, lv.raison
    for c in copies:
        x = ligne(c.cle, "livre_copie", c.chemin, c.source)
        if x is not None:
            x.fichiers, x.nb_pistes, x.taille, x.raison = c.fichiers, c.nb_pistes, c.taille, c.raison
    for k, x in existantes.items():
        if k not in vues and x.statut == "proposee" and not x.corrige \
                and (x.source in sources or x.source == "ia" or x.type == "livre_copie"):
            await db.delete(x)
            compte["retirees"] += 1
    await db.commit()
    return compte


# --------------------------------------------------------------------------- #
# Étape 3 : l'IA locale, la nuit                                                #
# --------------------------------------------------------------------------- #
async def identifier_par_ia(db: AsyncSession, depot: Depot, emp: Emplacement, ia_livres: Proposeur,
                            ia_auteurs: Proposeur, arret: Callable[[], bool] | None = None) -> dict:
    """Corrige l'orthographe des auteurs, puis lit les livres douteux. Une IA indisponible n'efface rien : ce qui
    est trouvé est gardé, le reste attend la nuit suivante."""
    if base_de(emp) is None:
        return {"statut": "ignore", "message": "cet emplacement n'est pas le partage de la musique"}
    lignes = (await db.execute(select(PlanAlbum).where(
        PlanAlbum.emplacement_id == emp.id, PlanAlbum.type == "livre"))).scalars().all()
    noms, douteux = await _pour_ia(db, emp.id, lignes)
    citees = {x.id: await _pistes_citees(depot, emp, x) for x in douteux}
    await db.commit()   # pas de transaction ouverte pendant les minutes de calcul de l'IA
    message, corriges, reconnus = None, 0, 0
    # 1. Les auteurs : une orthographe juste pour toutes leurs propositions.
    for i in range(0, len(noms), PAQUET_AUTEURS):
        if arret is not None and arret():
            message = "arrêté à la demande"
            break
        paquet = noms[i:i + PAQUET_AUTEURS]
        try:
            reponse = await ia_auteurs("\n".join(f"{n}. {nom}" for n, nom in enumerate(paquet, 1)))
        except Exception as exc:  # noqa: BLE001 — une IA indisponible arrête l'IA, pas la tâche
            message = _panne(emp, exc)
            break
        justes = livres.lire_auteurs_ia(reponse, paquet)
        for nom in paquet:   # retenu, corrigé ou non : on ne redemande pas chaque nuit
            db.add(PlanAlbum(emplacement_id=emp.id, cle=f"auteur|{nom}", type="livre_auteur", chemin=nom,
                             artiste=justes.get(nom, ""), source="ia", statut="proposee", corrige=False))
        for x in lignes:
            if x.statut == "proposee" and not x.corrige and x.artiste in justes:
                x.artiste = justes[x.artiste]
                corriges += 1
        await db.commit()
    # 2. Les livres douteux.
    for i in range(0, len(douteux), PAQUET_IA) if message is None else ():
        if arret is not None and arret():
            message = "arrêté à la demande"
            break
        paquet = douteux[i:i + PAQUET_IA]
        try:
            reponse = await ia_livres(_liste_pour_ia(paquet, citees))
        except Exception as exc:  # noqa: BLE001
            message = _panne(emp, exc)
            break
        for n, r in livres.lire_reponse_ia(reponse, len(paquet)).items():
            x = paquet[n - 1]
            await db.refresh(x)
            if x.statut != "proposee" or x.corrige:
                continue   # Thomas a décidé pendant que l'IA réfléchissait
            x.artiste, x.album, x.cycle, x.numero = r["auteur"], r["titre"], r["cycle"], r["numero"]
            x.source, x.confiance, x.raison = "ia", r["confiance"], r["raison"]
            reconnus += 1
        await db.commit()
    return {"statut": "termine", "auteurs_vus": len(noms), "auteurs_corriges": corriges, "douteux": len(douteux),
            "reconnus": reconnus,
            "message": message or f"{reconnus} livre(s) relu(s) sur {len(douteux)}, {corriges} correction(s) d'auteur"}


async def _pour_ia(db: AsyncSession, emplacement_id: int, lignes: list[PlanAlbum] | None = None
                   ) -> tuple[list[str], list[PlanAlbum]]:
    """Ce qui reste pour l'IA : les auteurs jamais soumis, et les livres douteux qu'elle n'a pas encore lus. Ce
    qu'elle a déjà vu n'y est plus : un recalcul n'enfile pas une nuit d'IA pour rien."""
    if lignes is None:
        lignes = (await db.execute(select(PlanAlbum).where(
            PlanAlbum.emplacement_id == emplacement_id, PlanAlbum.type == "livre"))).scalars().all()
    deja = {x.chemin: x.artiste for x in (await db.execute(select(PlanAlbum).where(
        PlanAlbum.emplacement_id == emplacement_id, PlanAlbum.type == "livre_auteur"))).scalars()}
    vus = set(deja) | {v for v in deja.values() if v}
    a_voir = [x for x in lignes if x.statut == "proposee" and not x.corrige]
    noms = sorted({x.artiste for x in a_voir if x.artiste} - vus)
    douteux = [x for x in a_voir if x.source != "ia" and (x.confiance or 0) < livres.DOUTEUX]
    return noms, douteux


def _panne(emp: Emplacement, exc: Exception) -> str:
    log.warning("Livres audio : IA indisponible", emplacement_id=emp.id, erreur=type(exc).__name__)
    return f"IA indisponible ({type(exc).__name__}) : à relancer"


async def _pistes_citees(depot: Depot, emp: Emplacement, x: PlanAlbum) -> list[str]:
    d = (x.disques or [{"chemin": x.chemin, "fichiers": None}])[0]
    if d.get("fichiers"):
        return list(d["fichiers"])[:PISTES_CITEES]
    enfants = await depot.enfants(emp.id, d["chemin"])
    return sorted(n for n, c in enfants.items() if not c.est_dossier)[:PISTES_CITEES]


def _liste_pour_ia(paquet: list[PlanAlbum], citees: dict[int, list[str]]) -> str:
    lignes = []
    for n, x in enumerate(paquet, 1):
        lignes.append(f"{n}. {x.chemin}\n   lu : auteur « {x.artiste} », titre « {x.album} »"
                      + (f", cycle « {x.cycle} »" if x.cycle else "")
                      + "\n   pistes : " + " | ".join(citees.get(x.id, [])))
    return "\n".join(lignes)


@avec_usage("analyse")
async def proposer_livres_par_ia(liste: str) -> dict:
    from services import prompts, runtime_config
    from services.ollama_service import OllamaService
    from utils.json_ia import lire_objet

    texte = await OllamaService().generate(prompts.rendre("rangement.livres", liste=liste),
                                           model=runtime_config.model_for("classement_plan"), format="json")
    return lire_objet(texte, strict=False) or {}


@avec_usage("analyse")
async def proposer_auteurs_par_ia(liste: str) -> dict:
    from services import prompts, runtime_config
    from services.ollama_service import OllamaService
    from utils.json_ia import lire_objet

    texte = await OllamaService().generate(prompts.rendre("rangement.livres_auteurs", liste=liste),
                                           model=runtime_config.model_for("classement_plan"), format="json")
    return lire_objet(texte, strict=False) or {}


# --------------------------------------------------------------------------- #
# Décisions de Thomas                                                           #
# --------------------------------------------------------------------------- #
def livre_de(x: PlanAlbum) -> Livre:
    return Livre(x.artiste, x.album, x.cycle or "", x.numero, list(x.disques or []))


def destination_de(emp: Emplacement, x: PlanAlbum, disque: str = "") -> str:
    """Où ira l'élément : le dossier du livre (ou de son CD), ou, pour une copie, le dossier de mise à l'écart."""
    if x.type == "livre":
        return livres.destination(base_de(emp) or "", livre_de(x), disque)
    parent = x.chemin if x.fichiers is not None else x.chemin.rpartition("/")[0]
    return musique.joindre(musique.QUARANTAINE, parent)


def _taille(c: Connu) -> int:
    return (c.totaux[0] if c.totaux else 0) if c.est_dossier else c.taille


def _morceaux(x: PlanAlbum) -> list[dict]:
    if x.type == "livre_copie":
        return [{"chemin": x.chemin, "fichiers": x.fichiers, "disque": ""}]
    return list(x.disques or [])


async def _elements(depot: Depot, emp: Emplacement, x: PlanAlbum) -> list[tuple[str, Connu, str, bool]]:
    """(chemin, ce que le dépôt en sait, destination, contenu) de chaque élément à déplacer ; vide si l'un d'eux a
    bougé depuis le calcul (on ne range pas un livre à moitié)."""
    sortie = []
    for m in _morceaux(x):
        dest = destination_de(emp, x, m.get("disque", ""))
        if not dest:
            return []
        if m.get("fichiers") is None:
            connu = await depot.dossier(emp.id, m["chemin"])
            if connu is None:
                return []
            sortie.append((m["chemin"], connu, dest, x.type == "livre"))
        else:
            enfants = await depot.enfants(emp.id, m["chemin"])
            if not all(f in enfants for f in m["fichiers"]):
                return []
            sortie += [(chemin_enfant(m["chemin"], f), enfants[f], dest, False) for f in m["fichiers"]]
    return sortie


async def accepter(db: AsyncSession, depot: Depot, emp: Emplacement, lignes: list[PlanAlbum], par: str | None) -> dict:
    """« Accepter » : chaque livre devient une proposition VALIDÉE par dossier de pistes (ses CD vont dans `CD n`),
    qui attend dans « Ranger ce qui est validé ». Une décision déjà prise ailleurs sur le même élément est gardée."""
    existantes = {p.chemin: p for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.emplacement_id == emp.id))).scalars().all()}
    compte = {"acceptees": 0, "elements": 0, "deja_decides": 0, "introuvables": 0}
    maintenant = datetime.now(timezone.utc)
    for x in lignes:
        if x.statut == "acceptee" or x.type not in TYPES:
            continue
        elements = await _elements(depot, emp, x)
        if not elements:
            compte["introuvables"] += 1   # bougé depuis le calcul : la ligne reste proposée
            continue
        poses = 0
        for chemin, connu, dest, contenu in elements:
            p = existantes.get(chemin)
            if p is not None and p.par != PAR and p.statut in ("validee", "refusee", "rangee"):
                compte["deja_decides"] += 1
                continue
            if p is None:
                p = existantes[chemin] = PlanProposition(emplacement_id=emp.id, chemin=chemin)
                db.add(p)
            p.est_dossier, p.taille, p.destination, p.contenu = connu.est_dossier, _taille(connu), dest, contenu
            p.noeud_id = p.regle_id = p.nouveau_nom = p.noms_prevus = None
            p.par, p.confiance, p.statut = PAR, x.confiance, "validee"
            p.raison = "Copie identique à mettre de côté" if x.type == "livre_copie" else "Livre audio par auteur et titre"
            p.valide_par, p.valide_le, p.calcule_le = par, maintenant, maintenant
            poses += 1
        if not poses:
            continue
        x.statut, x.decide_par, x.decide_le = "acceptee", par, maintenant
        compte["acceptees"] += 1
        compte["elements"] += poses
    await db.commit()
    return compte


def _chemins(x: PlanAlbum) -> list[str]:
    sortie = []
    for m in _morceaux(x):
        sortie += [m["chemin"]] if m.get("fichiers") is None else [chemin_enfant(m["chemin"], f) for f in m["fichiers"]]
    return sortie


async def revenir(db: AsyncSession, lignes: list[PlanAlbum]) -> dict:
    """« Reprendre » : une ligne ignorée, ou acceptée et pas encore rangée, redevient à décider."""
    compte = {"reprises": 0, "deja_rangees": 0}
    for x in lignes:
        if x.statut == "acceptee":
            props = (await db.execute(select(PlanProposition).where(
                PlanProposition.emplacement_id == x.emplacement_id, PlanProposition.par == PAR,
                PlanProposition.chemin.in_(_chemins(x))))).scalars().all()
            if any(p.statut == "rangee" for p in props):
                compte["deja_rangees"] += 1   # c'est l'annulation du lot qui défait un rangement
                continue
            for p in props:
                await db.delete(p)
        x.statut, x.decide_par, x.decide_le = "proposee", None, None
        compte["reprises"] += 1
    await db.commit()
    return compte


# --------------------------------------------------------------------------- #
# Étape 4 : numéroter les pistes des livres rangés                              #
# --------------------------------------------------------------------------- #
async def proposer_numeros(db: AsyncSession, depot: Depot, emp: Emplacement) -> dict:
    """`001.mp3`, `002.mp3`… dans l'ordre d'écoute, pour les dossiers des livres DÉJÀ à leur place (rangés par un
    lot, ou trouvés en place). Ordre ambigu ou nom déjà pris : rien pour ce dossier. Les étiquettes ne changent pas."""
    try:
        _, analyse = await analyser_emplacement(db, depot, emp)
    except LivresRefus as exc:
        return {"statut": "ignore", "message": str(exc)}
    ranges = {d.casefold() for d in analyse.dossiers_en_place}
    rangees = {p.chemin for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.emplacement_id == emp.id, PlanProposition.par == PAR,
        PlanProposition.statut == "rangee"))).scalars()}
    for x in (await db.execute(select(PlanAlbum).where(
            PlanAlbum.emplacement_id == emp.id, PlanAlbum.type == "livre", PlanAlbum.statut == "acceptee"))).scalars():
        for d in x.disques or []:
            if d["chemin"] in rangees and d.get("fichiers") is None:   # le lot est passé : le CD est à sa place
                ranges.add(destination_de(emp, x, d.get("disque", "")).casefold())
    base = base_de(emp) or ""
    par_dossier: dict[str, dict[str, int]] = defaultdict(dict)
    for chemin, taille in await depot.fichiers(emp.id, base):
        dossier, nom = posixpath.split(chemin)
        if dossier.casefold() in ranges:
            par_dossier[dossier][nom] = taille

    toutes = {p.chemin: p for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.emplacement_id == emp.id, PlanProposition.est_dossier.is_(False)))).scalars()}
    compte = {"proposees": 0, "gardees": 0, "ambigus": 0, "retirees": 0}
    vus: set[str] = set()
    for dossier, fichiers in sorted(par_dossier.items()):
        voulus = livres.numeroter(list(fichiers))
        if voulus is None:
            compte["ambigus"] += 1
            continue
        for nom, nouveau in voulus.items():
            chemin = f"{dossier}/{nom}"
            p = toutes.get(chemin)
            if p is not None and p.nouveau_nom is None and p.statut == "validee":
                continue   # un déplacement accepté attend son lot : on numérotera ensuite
            vus.add(chemin)
            if p is not None and p.nouveau_nom == nouveau and p.statut in ("validee", "refusee", "rangee"):
                compte["gardees"] += 1
                continue
            if p is None:
                p = PlanProposition(emplacement_id=emp.id, chemin=chemin)
                db.add(p)
            p.est_dossier, p.taille, p.destination, p.nouveau_nom = False, fichiers[nom], dossier, nouveau
            p.contenu, p.noeud_id, p.regle_id, p.noms_prevus = False, None, None, None
            p.par, p.raison, p.confiance, p.statut = PAR_NUMEROS, "Ordre d'écoute", 1.0, "proposee"
            p.valide_par = p.valide_le = None
            compte["proposees"] += 1
    for chemin, p in toutes.items():
        if chemin not in vus and p.nouveau_nom and p.par == PAR_NUMEROS and p.statut == "proposee":
            await db.delete(p)
            compte["retirees"] += 1
    await db.commit()
    message = (f"{compte['proposees']} piste(s) à numéroter" if par_dossier
               else "aucun livre rangé pour l'instant : accepte des livres et range-les d'abord")
    return {"statut": "termine", "dossiers": len(par_dossier), **compte, "message": message}
