"""
Plan de purge des doublons de l'index — plan cohérence-structure, étape 11 bis
==============================================================================
Calcule (SANS rien supprimer) les doublons de l'index et le document à conserver par groupe. Base commune
au dry-run (« Tester la présence ») et à la purge réelle de `routers/documents_maintenance.py` : les deux
voient exactement le même plan. Déplacé du routeur, qui ne garde que la requête et la réponse.
"""
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from models.document import Document

# Priorité de conservation par statut (plus grand = meilleur)
STATUT_PRIO = {"enriched": 3, "extracted": 2, "pending": 1, "error": 0}


def meilleur(docs: list[Document]) -> Document:
    """Retourne le document à conserver parmi un groupe de doublons."""
    return max(
        docs,
        key=lambda d: (STATUT_PRIO.get(d.statut, 0), d.created_at or 0),
    )


async def calcul_purge(db: AsyncSession) -> tuple[dict, list[dict]]:
    """
    Calcule (SANS rien supprimer) les doublons de l'index et le document à conserver par
    groupe : même hash SHA256 (contenu identique) ou même chemin absolu (re-scan). Retourne
    (`a_supprimer` = {id: Document}, `groupes` = détail par groupe). Base commune au dry-run
    (« Tester la présence ») et à la purge réelle → les deux voient exactement le même plan.
    """
    a_supprimer: dict = {}
    groupes: list[dict] = []

    async def _traiter(cle_type: str, valeurs: list, colonne):
        # Une requête PAR LOT de valeurs, sans le texte extrait ni les métadonnées Tika (seuls
        # nom, chemin, statut servent). Avant (audit du 28/09/2026, M7) : une requête par groupe
        # de doublons, chacune rapatriant le texte intégral — des centaines d'allers-retours
        # lourds après un gros import.
        from collections import defaultdict

        par_valeur: dict = defaultdict(list)
        for i in range(0, len(valeurs), 1000):
            lot = valeurs[i:i + 1000]
            for d in (await db.execute(
                select(Document).options(defer(Document.texte_extrait), defer(Document.tika_metadata))
                .where(colonne.in_(lot))
            )).scalars().all():
                par_valeur[getattr(d, colonne.key)].append(d)

        for v in valeurs:
            docs = par_valeur.get(v, [])
            if len(docs) < 2:
                continue
            garder = meilleur(docs)
            supprimer = [d for d in docs if d.id != garder.id]
            for d in supprimer:
                a_supprimer[d.id] = d
            groupes.append({
                "type": cle_type,
                "garder": {"nom": garder.nom, "chemin": garder.chemin, "statut": garder.statut},
                "supprimer": [{"nom": d.nom, "chemin": d.chemin} for d in supprimer],
            })

    hashes_dup = (await db.execute(
        select(Document.hash_sha256).group_by(Document.hash_sha256).having(func.count() > 1)
    )).scalars().all()
    await _traiter("hash", [h for h in hashes_dup if h], Document.hash_sha256)

    chemins_dup = (await db.execute(
        select(Document.chemin).group_by(Document.chemin).having(func.count() > 1)
    )).scalars().all()
    await _traiter("chemin", [c for c in chemins_dup if c], Document.chemin)

    return a_supprimer, groupes
