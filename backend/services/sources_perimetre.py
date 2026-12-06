"""
Périmètre d'une synchronisation / indexation — plan cohérence-structure, étape 11 bis
=====================================================================================
Dossier de l'arbre des documents → source qui y donne accès. Déplacé de `routers/sources.py` : le routeur
lit la requête, appelle ce service et enfile le job.
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.source import USAGE_GED, Source
from services.erreurs_metier import Invalide


async def resoudre_perimetre(db: AsyncSession, chemin: str) -> tuple[Source, str | None, str]:
    """
    Dossier de l'arbre des documents → (source, partage, chemin relatif à la source).

    L'arbre ne connaît que des chemins de documents (`smb://hôte/partage/dossier`, ou un chemin
    local absolu) : c'est ici qu'on retrouve la source qui sait y accéder. Lève `Invalide` (422) avec un
    message affichable quand le dossier ne peut pas être traité seul.
    """
    chemin = chemin.strip().rstrip("/")
    # Sources de la GED seulement, la plus ancienne d'abord (même règle que `file_access._source_smb`).
    sources = (await db.execute(select(Source).where(Source.usage == USAGE_GED)
                                .order_by(Source.created_at, Source.id))).scalars().all()

    if chemin.startswith("smb://"):
        hote, _, reste = chemin[len("smb://"):].partition("/")
        partage, _, dossier = reste.partition("/")
        # La source qui SUIT ce partage, sinon la plus ancienne de l'hôte (plan partages, 4b).
        from services.sources_partages import source_lectrice
        src = await source_lectrice(db, hote, partage or None)
        if not src:
            raise Invalide(f"Aucune source réseau ne correspond à {hote}.")
        if not partage:
            raise Invalide("Choisis un partage ou un dossier : ici, c'est "
                           "toute la source (utilise Paramètres › Sources pour la traiter en entier).")
        if ".." in dossier.split("/"):
            raise Invalide("Chemin invalide.")
        return src, partage, "/" + dossier if dossier else "/"

    if chemin.startswith("/"):
        from utils.file_utils import sous_chemin
        for s in sources:
            base = (s.chemin_base or "").rstrip("/")
            if s.type != "local" or not base:
                continue
            if chemin == base or chemin.startswith(base + "/"):
                relatif = chemin[len(base):] or "/"
                try:
                    sous_chemin(base, relatif)        # refuse un `..` qui sortirait de la source
                except ValueError:
                    raise Invalide("Chemin invalide.")
                return s, None, relatif
        raise Invalide("Ce dossier n'appartient à aucune source locale "
                       "(il est au-dessus du dossier configuré, ou la source a été supprimée).")

    raise Invalide("Cette source ne se synchronise pas dossier par dossier.")
