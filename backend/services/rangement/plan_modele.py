"""
Plan de classement — les modèles de départ d'un partage (sorti de `plan.py`, plafond de 800 lignes).

- `media` (C5, C6) : rubriques verrouillées (Plex lit les dossiers par leur nom), `00-A-TRIER`, trois règles.
- tout autre partage : « les dossiers actuels » (option A du 12/12/2026, docs/decision-rangement-homes-tom.md).
"""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.plan_classement import PlanNoeud, PlanRegle
from services.rangement import series
from services.rangement.depot import Depot, Emplacement
from services.rangement.plan import (A_RANGER_MEDIA, A_TRIER, DESCRIPTIONS_MEDIA, RUBRIQUES_SERIES,
                                     _racines_imbriquees, est_a_trier, partage_de)

PARTAGE_MEDIA = "media"
DESCRIPTION_A_TRIER = "Ce qui n'a pas encore sa place."


async def charger_modele(db: AsyncSession, depot: Depot, emp: Emplacement) -> dict:
    """Modèle de départ du partage de l'emplacement : celui de `media` (C5, C6), sinon « les dossiers
    actuels » (option A du 12/12/2026, docs/decision-rangement-homes-tom.md)."""
    partage = partage_de(emp)
    if partage is None:
        raise ValueError("Seul un emplacement du serveur a un plan de classement.")
    if partage == PARTAGE_MEDIA:
        return await charger_modele_media(db, depot, emp)
    return await charger_modele_dossiers(db, depot, emp)


class _Noeuds:
    """Les nœuds d'un partage pendant le chargement d'un modèle : ce qui existe n'est jamais recréé."""

    def __init__(self, db: AsyncSession, partage: str, existants: dict[str, PlanNoeud]) -> None:
        self.db, self.partage, self.existants, self.crees = db, partage, existants, 0

    @classmethod
    async def de(cls, db: AsyncSession, partage: str) -> "_Noeuds":
        return cls(db, partage, {n.chemin: n for n in (await db.execute(
            select(PlanNoeud).where(PlanNoeud.partage == partage))).scalars().all()})

    def noeud(self, nom: str, verrouille: bool, description: str | None) -> PlanNoeud:
        if nom in self.existants:
            return self.existants[nom]
        n = PlanNoeud(partage=self.partage, nom=nom, chemin=nom, verrouille=verrouille, origine="modele",
                      description=description)
        self.db.add(n)
        self.existants[nom] = n
        self.crees += 1
        return n


async def _dossiers_racine(depot: Depot, emp: Emplacement) -> list[str]:
    """Les dossiers de 1er niveau de l'emplacement qui peuvent devenir des rubriques : ni caché, ni un
    autre emplacement imbriqué (un autre NAS)."""
    ailleurs = await _racines_imbriquees(depot, emp)
    return [nom for nom, connu in sorted((await depot.enfants(emp.id, "")).items())
            if connu.est_dossier and nom not in ailleurs and not nom.startswith(".")]


async def charger_modele_dossiers(db: AsyncSession, depot: Depot, emp: Emplacement) -> dict:
    """Modèle « les dossiers actuels » (homes/Tom, option A) : chaque dossier de 1er niveau devient une
    rubrique VERROUILLÉE — la numérotation de Thomas est le plan, rien n'est renommé. Un dossier « à
    trier » (`@@@-trier URGENT`) en est une aussi : son contenu devient à placer (`candidats`), et l'IA
    sait que ce n'est pas une place (`_placement`). Sans dossier à trier, `00-A-TRIER` est ajouté. Aucune
    règle de départ. Idempotent.

    Limite connue : les nœuds sont rangés PAR PARTAGE. Un 2ᵉ emplacement de `homes` (homes/MLB) verrait ces
    rubriques de Tom ; à revoir le jour où on le déclare."""
    partage = partage_de(emp)
    if partage is None:
        raise ValueError("Seul un emplacement du serveur a un plan de classement.")
    noeuds = await _Noeuds.de(db, partage)
    dossiers = await _dossiers_racine(depot, emp)
    for nom in dossiers:
        noeuds.noeud(nom, True, DESCRIPTION_A_TRIER if est_a_trier(nom) else None)
    if not any(est_a_trier(nom) for nom in noeuds.existants):
        noeuds.noeud(A_TRIER, False, DESCRIPTION_A_TRIER)
    await db.commit()
    return {"partage": partage, "noeuds_crees": noeuds.crees, "regles_creees": 0}


async def charger_modele_media(db: AsyncSession, depot: Depot, emp: Emplacement) -> dict:
    """Modèle de départ de `media` (C5, C6) : ses dossiers de 1er niveau deviennent des nœuds
    VERROUILLÉS (Plex les lit par leur nom), plus `00-A-TRIER` ; trois règles de départ. Idempotent :
    ce qui existe déjà n'est pas recréé."""
    partage = partage_de(emp)
    if partage is None:
        raise ValueError("Seul un emplacement du serveur a un plan de classement.")
    noeuds = await _Noeuds.de(db, partage)
    existants, noeud = noeuds.existants, noeuds.noeud

    noeud(A_TRIER, False, DESCRIPTION_A_TRIER)
    for nom in await _dossiers_racine(depot, emp):
        if nom not in A_RANGER_MEDIA:
            n = noeud(nom, True, DESCRIPTIONS_MEDIA.get(nom.casefold()))
            if n.description is None and nom.casefold() in DESCRIPTIONS_MEDIA:   # modèle rechargé
                n.description = DESCRIPTIONS_MEDIA[nom.casefold()]
            if nom.casefold() in RUBRIQUES_SERIES and not n.gabarit:   # règle de nommage (15/11/2026)
                n.gabarit = series.GABARIT
    await db.flush()

    regles_crees = 0
    deja = {(r.type, r.valeur) for r in (await db.execute(select(PlanRegle))).scalars().all()}
    depart = [
        ("motif_nom", "*[sS][0-9][0-9][eE][0-9][0-9]*", "Series", 10, "Un épisode (S01E02) va dans les séries."),
        ("extension", "epub,mobi,azw3,cbz,cbr", "Ebook", 20, "Les livres électroniques."),
        ("famille", "Logiciels", A_TRIER, 90, "Un logiciel n'a rien à faire dans la médiathèque."),
    ]
    for type_, valeur, cible, priorite, description in depart:
        n = existants.get(cible)
        if n is None or (type_, valeur) in deja:
            continue
        db.add(PlanRegle(priorite=priorite, type=type_, valeur=valeur, noeud_id=n.id, active=True,
                         origine="modele", description=description,
                         valide_par="conception validée (13/11/2026)", valide_le=datetime.now(timezone.utc)))
        regles_crees += 1
    await db.commit()
    return {"partage": partage, "noeuds_crees": noeuds.crees, "regles_creees": regles_crees}
