"""
Le lieu des photos (plan docs/plan-metadonnees-en-masse.md, étape 5, 21/12/2026) — à la fin de chaque lecture.
=============================================================================================================
EN BASE seulement : ni NAS, ni internet, ni IA. La première source qui répond gagne :

1. la position écrite par l'appareil → sa commune (`communes`), posée d'office (décision D2) ;
2. les photos voisines : même dossier, moins de `ECART` d'écart avec des photos à position. Deux communes différentes
   dans cet intervalle : rien n'est proposé ;
3. une commune citée dans le nom du dossier (« vacances hyeres aout 2007 »), ou d'un dossier au-dessus.

Tout est recalculé à chaque passe, mais seules les différences s'écrivent : une photo lue plus tard peut situer ses
voisines, un dossier renommé retire sa proposition. Une saisie ou une valeur validée ne bouge jamais (`peut_ecrire`).
"""

from __future__ import annotations

import asyncio
import posixpath
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import select

from models.document import Document
from models.document_infos import DocumentInfos
from services.rangement import infos_documents as inf
from services.rangement.communes import Communes, Lieu
from services.rangement.infos_documents import Valeur
from utils.sql_like import commence_par

ECART = timedelta(hours=2)
LOT = 1_000


def commune_du_dossier(chemin: str, communes: Communes) -> Lieu | None:
    """La commune citée par le dossier le plus proche qui en cite une. Deux dans le même nom : aucune. PURE."""
    for nom in inf.dossiers(chemin):
        if trouvees := communes.citees(nom):
            return trouvees.pop() if len(trouvees) == 1 else None
    return None


def situer(dossier: list, chemin: str, maintenant: datetime, communes: Communes) -> dict:
    """Pour les photos d'UN dossier (id, latitude, longitude, prise_le) : {id: (Valeur, pays)} ou None. PURE."""
    r: dict = {}
    reperes: list[tuple[datetime, Lieu]] = []
    sans = []
    for p in dossier:
        lieu = communes.lieu(p.latitude, p.longitude) if p.latitude is not None and p.longitude is not None else None
        # Une horloge jamais réglée donne la même heure à des photos sans rapport.
        heure = p.prise_le if p.prise_le is not None and inf.doute_exif(p.prise_le, maintenant) is None else None
        if lieu is None:
            sans.append((p.id, heure))
            continue
        r[p.id] = (Valeur(lieu.commune, "gps", "posee"), lieu.pays)
        if heure is not None:
            reperes.append((heure, lieu))
    reperes.sort()
    heures = [h for h, _ in reperes]
    du_dossier = commune_du_dossier(chemin, communes) if sans else None
    for i, heure in sans:
        proches = set() if heure is None else {
            lieu for _, lieu in reperes[bisect_left(heures, heure - ECART):bisect_right(heures, heure + ECART)]}
        if len(proches) == 1:
            lieu = next(iter(proches))
            r[i] = (Valeur(lieu.commune, "voisines", "proposee"), lieu.pays)
        elif du_dossier is not None and not proches:
            r[i] = (Valeur(du_dossier.commune, "dossier", "proposee"), du_dossier.pays)
        else:
            r[i] = None
    return r


def actuelle(infos) -> Valeur | None:
    """Le lieu connu d'une ligne de `documents_infos`."""
    return Valeur(infos.lieu_valeur, infos.lieu_source, infos.lieu_etat, None, infos.lieu_note) if infos.lieu_etat else None


def a_changer(infos, voulu: tuple[Valeur, str] | None) -> bool:
    """Y a-t-il quelque chose à écrire ? PURE."""
    avant = actuelle(infos)
    if voulu is None:
        return inf.peut_retirer(avant)
    return (avant, infos.lieu_pays if avant else None) != voulu and inf.peut_ecrire(avant, voulu[0])


def _calculer(lignes: list, maintenant: datetime) -> dict:
    """Ce qui doit changer, pour toutes les photos. Long (chargement des communes) : hors de la boucle principale."""
    communes, changes = Communes(), {}
    par_dossier: dict[str, list] = {}
    for x in lignes:
        par_dossier.setdefault(posixpath.dirname(x.chemin), []).append(x)
    for siennes in par_dossier.values():
        voulus = situer(siennes, siennes[0].chemin, maintenant, communes)
        changes |= {x.id: voulus[x.id] for x in siennes if a_changer(x, voulus[x.id])}
    return changes


async def completer(fabrique, extensions: tuple[str, ...], ignore: Callable[[str], bool], maintenant: datetime,
                    prefixe: str | None = None, arret: Callable[[], bool] = lambda: False) -> Counter:
    """Situe toutes les photos déjà lues, ou celles sous `prefixe`. Rend les comptes de ce qui a changé."""
    I = DocumentInfos  # noqa: E741
    q = (select(Document.id, Document.chemin, I.latitude, I.longitude, I.prise_le, I.lieu_valeur, I.lieu_pays,
                I.lieu_source, I.lieu_etat, I.lieu_note).join(I, I.document_id == Document.id)
         .where(Document.extension.in_(extensions), Document.statut != "absent", I.entete_lu_le.is_not(None)))
    if prefixe:
        q = q.where(commence_par(Document.chemin, prefixe.rstrip("/") + "/"))
    async with fabrique() as db:
        lignes = [x for x in (await db.execute(q)).all() if not ignore(x.chemin)]
    bilan: Counter = Counter()
    if not lignes:
        return bilan
    changes = await asyncio.to_thread(_calculer, lignes, maintenant)
    del lignes
    ids = sorted(changes)
    for n in range(0, len(ids), LOT):
        if arret():
            break
        async with fabrique() as db:
            # Relu sous verrou : une personne a pu saisir pendant le calcul.
            for infos in (await db.execute(select(I).where(I.document_id.in_(ids[n:n + LOT])).order_by(I.document_id)
                                           .with_for_update())).scalars():
                voulu = changes[infos.document_id]
                if not a_changer(infos, voulu):
                    continue
                v, pays = voulu or (None, None)
                infos.lieu_valeur, infos.lieu_source, infos.lieu_etat, infos.lieu_note = (
                    (v.valeur, v.source, v.etat, v.note) if v else (None,) * 4)
                infos.lieu_pays = pays
                bilan[f"lieu_{v.source}" if v else "lieu_retire"] += 1
            await db.commit()
    return bilan
