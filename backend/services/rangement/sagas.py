"""
Rangement — regrouper les sagas de films (plan `docs/plan-sagas-films.md`, étape 1, 28/11/2026).

Fonctions PURES : à partir des collections Plex (`plex.bibliotheques_films`), dire quelles sagas
proposer dans chaque rubrique du périmètre (D3 : Films et Dessins Animes), sous quel nom court (D1), un
dossier par rubrique pour une saga mixte (D2). Rien n'est écrit ici ; l'IA (étape 2) complète la nuit.

Un « membre » est l'élément de 1er niveau de la rubrique qui contient le film : le dossier du film
(`Films/Dune (2021)`) ou le fichier posé seul (`Films/Dune.2021.mkv`). Un film déjà rangé dans le dossier
de sa saga (`Films/Dune/Dune (2021)`) est « rangé » : compté, jamais reproposé.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from services.ollama_service import avec_usage
from services.rangement.depot import Depot, Emplacement
from services.rangement.plex import BibliothequeFilms, relatif

log = get_logger(__name__)

#: D3 — rubriques où l'on cherche des sagas (comparaison sans casse ni accents).
RUBRIQUES_SAGAS = frozenset({"films", "dessins animes"})

# « Dune Collection », « Collection Dune », « James Bond - Saga », « La saga Harry Potter », « Saga : Alien »
_MOTS = r"(?:la\s+saga|la\s+collection|collection|saga)"
_DEBUT = re.compile(rf"^\s*{_MOTS}\s*[-:–]?\s*", re.IGNORECASE)
_FIN = re.compile(rf"\s*[-:–]?\s*{_MOTS}\s*$", re.IGNORECASE)


def cle(texte: str) -> str:
    """Forme de comparaison : sans accents, sans casse, espaces réduits (« Astérix » = « asterix »)."""
    t = unicodedata.normalize("NFD", texte)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().casefold()


def nom_court(collection: str) -> str:
    """D1 — le nom du dossier : la collection sans « Collection » ni « Saga » (« Dune Collection » → « Dune »).
    Caractères interdits dans un nom de dossier Windows/SMB remplacés (« : » → « - »)."""
    nom = _FIN.sub("", _DEBUT.sub("", collection)).strip(" -:–")
    nom = re.sub(r'[<>:"/\\|?*]', "-", nom or collection).strip(" .")
    return re.sub(r"\s+", " ", nom)


@dataclass
class Membre:
    chemin: str           # relatif à l'emplacement : `Films/Dune (2021)`
    titre: str
    annee: int | None
    range: bool = False   # déjà dans le dossier de la saga


@dataclass
class SagaProposee:
    rubrique: str
    nom: str
    collection: str               # le nom d'origine dans Plex
    source: str = "plex"
    membres: list[Membre] = field(default_factory=list)
    confiance: float | None = None    # IA seulement
    raison: str | None = None         # IA seulement

    @property
    def cle(self) -> str:
        return f"{cle(self.rubrique)}/{cle(self.nom)}"

    @property
    def a_ranger(self) -> list[Membre]:
        return [m for m in self.membres if not m.range]


def _membre(rel: str, nom_saga: str, titre: str, annee: int | None) -> Membre | None:
    """Le membre d'un fichier Plex (`rel` = chemin relatif à l'emplacement, `Films/…`)."""
    parts = rel.split("/")
    if len(parts) < 2:
        return None
    if len(parts) >= 3 and cle(parts[1]) == cle(nom_saga):
        # Déjà dans le dossier de la saga : le film est `Films/Dune/<dossier ou fichier du film>`.
        return Membre("/".join(parts[:3]), titre, annee, range=True)
    return Membre("/".join(parts[:2]), titre, annee)


def sagas_plex(bibliotheques: list[BibliothequeFilms], rubriques: dict[str, str]) -> list[SagaProposee]:
    """Les sagas à proposer d'après les collections Plex.

    `rubriques` : nœuds de 1er niveau du plan, nom en minuscules → nom réel ; seuls ceux du périmètre D3
    sont retenus. Une saga = (rubrique, nom court) : une saga mixte donne un dossier par rubrique (D2).
    Écartées : moins de 2 films, ou tous déjà rangés. Un film de plusieurs collections (« Marvel » et
    « Avengers ») figure dans chacune : l'acceptation (étape 3) tranche."""
    dans_portee = {k: v for k, v in rubriques.items() if cle(v) in RUBRIQUES_SAGAS}
    if not dans_portee:
        return []
    sagas: dict[tuple[str, str], SagaProposee] = {}
    for b in bibliotheques:
        for f in b.films:
            if not f.collections:
                continue
            rel = relatif(f.fichier, b.dossiers, dans_portee)
            if rel is None:
                continue
            rubrique = rel.split("/", 1)[0]
            for collection in f.collections:
                nom = nom_court(collection)
                m = _membre(rel, nom, f.titre, f.annee)
                if m is None:
                    continue
                s = sagas.setdefault((cle(rubrique), cle(nom)), SagaProposee(rubrique, nom, collection))
                if all(x.chemin != m.chemin for x in s.membres):   # plusieurs fichiers d'un même film
                    s.membres.append(m)
    sortie = [s for s in sagas.values() if len(s.membres) >= 2 and s.a_ranger]
    for s in sortie:
        s.membres.sort(key=lambda m: (m.annee or 9999, cle(m.titre)))
    return sorted(sortie, key=lambda s: (cle(s.rubrique), cle(s.nom)))


# --------------------------------------------------------------------------- #
# L'IA locale, pour les films sans collection Plex (étape 2, la nuit — D4)      #
# --------------------------------------------------------------------------- #
#: Noms envoyés par appel : triés par ordre alphabétique, les films d'une saga sont voisins.
PAQUET_IA = 150

ProposeurSagas = Callable[[str, list[str]], Awaitable[dict]]


def sagas_depuis_ia(reponse: dict, elements: list[tuple[str, str]], rubrique: str) -> list[SagaProposee]:
    """Les sagas d'une réponse de l'IA, VÉRIFIÉES : numéros existants, au moins 2 films distincts, un film
    dans une seule saga (la première qui le cite). `elements` : (chemin, nom) dans l'ordre numéroté.
    L'IA ne peut rien inventer : elle ne désigne que des numéros de la liste qu'on lui a donnée."""
    sortie: list[SagaProposee] = []
    pris: set[int] = set()
    for brut in (reponse or {}).get("sagas") or []:
        if not isinstance(brut, dict):
            continue
        nom = nom_court(str(brut.get("nom") or "").strip())
        if not nom:
            continue
        numeros: list[int] = []
        for n in brut.get("films") or []:
            try:
                i = int(n)
            except (TypeError, ValueError):
                continue
            if 1 <= i <= len(elements) and i not in pris and i not in numeros:
                numeros.append(i)
        if len(numeros) < 2:
            continue
        try:
            confiance = max(0.0, min(1.0, float(brut.get("confiance") or 0)))
        except (TypeError, ValueError):
            confiance = 0.0
        s = SagaProposee(rubrique, nom, collection="", source="ia", confiance=confiance,
                         raison=str(brut.get("raison") or "")[:300] or None,
                         membres=[Membre(elements[i - 1][0], elements[i - 1][1], None) for i in numeros])
        pris.update(numeros)
        sortie.append(s)
    return sortie


@avec_usage("analyse")
async def proposer_par_ia(rubrique: str, noms: list[str]) -> dict:
    """Une réponse brute de l'IA locale pour un paquet de noms (lue par `sagas_depuis_ia`)."""
    from services import prompts, runtime_config
    from services.ollama_service import OllamaService
    from utils.json_ia import lire_objet

    liste = "\n".join(f"{i}. {n}" for i, n in enumerate(noms, 1))
    texte = await OllamaService().generate(prompts.rendre("rangement.sagas", rubrique=rubrique, liste=liste),
                                           model=runtime_config.model_for("classement_plan"), format="json")
    return lire_objet(texte, strict=False) or {}


# --------------------------------------------------------------------------- #
# Mémoire des sagas (table `plan_sagas`)                                       #
# --------------------------------------------------------------------------- #
def _membres_json(s: SagaProposee) -> list[dict]:
    return [{"chemin": m.chemin, "titre": m.titre, "annee": m.annee, "range": m.range} for m in s.membres]


async def enregistrer(db: AsyncSession, emplacement_id: int, proposees: list[SagaProposee], source: str,
                      retirer: bool = True) -> dict:
    """Écrit les sagas d'une source. Gardées telles quelles : « ignoree » (plus jamais reproposée) ; une saga
    de Plex face à l'IA (Plex l'emporte). « acceptee » : ses membres sont mis à jour, rien d'autre. Le nom
    choisi par Thomas n'est jamais écrasé. `retirer` : les « proposee » de CETTE source disparues sont
    retirées (pas quand le calcul a été interrompu)."""
    from models.plan_classement import PlanSaga

    existantes = {s.cle: s for s in (await db.execute(
        select(PlanSaga).where(PlanSaga.emplacement_id == emplacement_id))).scalars().all()}
    maintenant = datetime.now(timezone.utc)
    compte = {"nouvelles": 0, "mises_a_jour": 0, "ignorees_gardees": 0, "retirees": 0}
    vues: set[str] = set()
    for p in proposees:
        s = existantes.get(p.cle)
        vues.add(p.cle)
        if s is not None and s.statut == "ignoree":
            compte["ignorees_gardees"] += 1
            continue
        if s is not None and s.source == "plex" and source == "ia":
            continue   # Plex l'emporte sur l'IA pour une même saga
        confiance, raison = p.confiance, p.raison
        if s is None:
            s = PlanSaga(emplacement_id=emplacement_id, cle=p.cle, rubrique=p.rubrique, nom=p.nom,
                         collection=p.collection or None, source=source, confiance=confiance, raison=raison,
                         membres=_membres_json(p), statut="proposee", calcule_le=maintenant)
            db.add(s)
            existantes[p.cle] = s
            compte["nouvelles"] += 1
            continue
        s.membres, s.calcule_le = _membres_json(p), maintenant
        if s.statut == "proposee":
            s.source, s.confiance, s.raison = source, confiance, raison
            s.collection = p.collection or s.collection
        compte["mises_a_jour"] += 1
    if retirer:
        for c, s in existantes.items():
            if c not in vues and s.source == source and s.statut == "proposee":
                await db.delete(s)
                compte["retirees"] += 1
    await db.commit()
    return compte


async def accepter(db: AsyncSession, depot: Depot, emp: Emplacement, saga, par: str | None) -> dict:
    """« Créer le dossier » (étape 3) : le nœud `<rubrique>/<nom>` entre dans le plan, et chaque film pas
    encore rangé reçoit une proposition vers lui (`par = "saga"`, que le calcul du plan garde). Une décision
    déjà prise sur un film (validée, refusée, rangée) n'est pas touchée. Rien n'est déplacé : un lot le fera."""
    from models.plan_classement import PlanNoeud, PlanProposition
    from services.rangement import plan

    if saga.statut == "acceptee":
        raise ValueError("Saga déjà acceptée.")
    partage = plan.partage_de(emp)
    if not partage:
        raise ValueError("Cet emplacement n'a pas de plan de classement.")
    noeuds = {n.chemin: n for n in (await db.execute(select(PlanNoeud).where(PlanNoeud.partage == partage))).scalars().all()}
    rubrique = noeuds.get(saga.rubrique)
    if rubrique is None:
        raise ValueError(f"La rubrique « {saga.rubrique} » n'est plus dans le plan.")
    chemin = f"{rubrique.chemin}/{saga.nom}"
    noeud = next((n for c, n in noeuds.items() if cle(c) == cle(chemin)), None)
    if noeud is None:
        source = "Plex" if saga.source == "plex" else "l'IA"
        noeud = PlanNoeud(partage=partage, parent_id=rubrique.id, nom=saga.nom, chemin=chemin, verrouille=False,
                          origine="ia" if saga.source == "ia" else "humain",
                          description=f"Saga « {saga.nom} », proposée par {source}.")
        db.add(noeud)
        await db.flush()
    existantes = {p.chemin: p for p in (await db.execute(select(PlanProposition).where(
        PlanProposition.emplacement_id == emp.id, PlanProposition.nouveau_nom.is_(None)))).scalars().all()}
    compte = {"proposees": 0, "deja_decidees": 0, "introuvables": 0, "deja_rangees": 0}
    for m in saga.membres or []:
        if m.get("range"):
            compte["deja_rangees"] += 1
            continue
        parent, _, nom = m["chemin"].rpartition("/")
        connu = (await depot.enfants(emp.id, parent)).get(nom)
        if connu is None:
            compte["introuvables"] += 1          # bougé ou disparu depuis le calcul
            continue
        p = existantes.get(m["chemin"])
        if p is not None and p.statut in ("validee", "refusee", "rangee"):
            compte["deja_decidees"] += 1
            continue
        if p is None:
            p = await plan.proposition_pour(db, emp.id, m["chemin"])
        taille = (connu.totaux[0] if connu.totaux else 0) if connu.est_dossier else connu.taille
        p.est_dossier, p.taille, p.contenu, p.nouveau_nom, p.noms_prevus = connu.est_dossier, taille, False, None, None
        p.destination, p.noeud_id, p.regle_id = noeud.chemin, noeud.id, None
        p.par, p.statut, p.confiance = "saga", "proposee", saga.confiance if saga.source == "ia" else 1.0
        p.raison = f"Saga « {saga.nom} » ({'Plex' if saga.source == 'plex' else 'IA'})"
        p.valide_par = p.valide_le = None
        p.calcule_le = datetime.now(timezone.utc)
        compte["proposees"] += 1
    saga.statut, saga.decide_par, saga.decide_le = "acceptee", par, datetime.now(timezone.utc)
    await db.commit()
    return {"dossier": noeud.chemin, **compte}


async def rubriques_du_plan(db: AsyncSession, emp: Emplacement) -> dict[str, str]:
    """Nœuds de 1er niveau du plan du partage de l'emplacement : nom en minuscules → nom réel."""
    from models.plan_classement import PlanNoeud
    from services.rangement import plan

    partage = plan.partage_de(emp)
    if not partage:
        return {}
    return {n.chemin.casefold(): n.chemin for n in (await db.execute(
        select(PlanNoeud).where(PlanNoeud.partage == partage))).scalars().all() if "/" not in n.chemin}


async def calculer(db: AsyncSession, depot: Depot, emp: Emplacement, *,
                   bibliotheques: list[BibliothequeFilms] | None = None, ia: ProposeurSagas | None = None,
                   arret: Callable[[], bool] | None = None) -> dict:
    """Recalcule les sagas d'un emplacement : d'après Plex (`bibliotheques`, None = Plex non lu, ses sagas
    restent), puis, si `ia`, d'après l'IA pour les films qu'aucune saga connue ne couvre."""
    from models.plan_classement import PlanSaga

    rubriques = await rubriques_du_plan(db, emp)
    portee = [r for r in rubriques.values() if cle(r) in RUBRIQUES_SAGAS]
    if not portee:
        return {"statut": "ignore", "message": "ni « Films » ni « Dessins Animes » dans le plan de cet emplacement"}
    resultat: dict = {"statut": "termine"}
    if bibliotheques is not None:
        resultat["plex"] = await enregistrer(db, emp.id, sagas_plex(bibliotheques, rubriques), "plex")
    if ia is None:
        return resultat

    connues = (await db.execute(select(PlanSaga).where(PlanSaga.emplacement_id == emp.id))).scalars().all()
    couverts = {m["chemin"] for s in connues if s.source == "plex" or s.statut != "proposee" for m in s.membres}
    noms_de_sagas = {cle(s.nom) for s in connues} | {cle(s.collection) for s in connues if s.collection}
    proposees: list[SagaProposee] = []
    interrompu: str | None = None
    for rubrique in portee:
        elements = sorted(((f"{rubrique}/{nom}", nom) for nom, _ in (await depot.enfants(emp.id, rubrique)).items()
                           if f"{rubrique}/{nom}" not in couverts and cle(nom) not in noms_de_sagas),
                          key=lambda e: cle(e[1]))
        for i in range(0, len(elements), PAQUET_IA):
            if arret is not None and arret():
                interrompu = "arrêté à la demande"
                break
            paquet = elements[i:i + PAQUET_IA]
            try:
                reponse = await ia(rubrique, [n for _, n in paquet])
            except Exception as exc:  # noqa: BLE001 — une IA indisponible arrête l'IA, pas la tâche
                log.warning("Sagas : IA indisponible", emplacement_id=emp.id, erreur=str(exc))
                interrompu = f"IA indisponible ({type(exc).__name__}) : à relancer"
                break
            proposees += sagas_depuis_ia(reponse, paquet, rubrique)
        if interrompu:
            break
    resultat["ia"] = await enregistrer(db, emp.id, proposees, "ia", retirer=interrompu is None)
    if interrompu:
        resultat["message"] = interrompu
    return resultat
