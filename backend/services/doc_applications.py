"""
Doc-applis hors routeur — plan cohérence-structure, étape 11, lot B
===================================================================
`ids_publies_dans_wiki` vivait dans `routers/doc_applications.py` : la recherche et le QA
l'importaient depuis un routeur. (Pas dans `docs_cockpit` : ce module importe `job_worker`.)
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from models.regle_classement import RegleClassement
from services.regles_classement import sous_dossier
from utils.sql_like import motif_like as _like


async def ids_publies_dans_wiki(db: AsyncSession) -> set:
    """
    Plan doc-applis, étape 3 (D4 revue le 03/12/2026, validée par Thomas) : les fiches GED des `.md`
    déposés QUI ONT LEUR PAGE dans le wiki. Les questions IA les écartent — le wiki, réindexé chaque nuit,
    répond déjà, une seule fois. La GED, elle, les garde (versions, supervision, recherche à l'écran), et
    un PDF ou un `.md` pas encore publié reste interrogeable. Requêtes bornées à la zone de dépôt.
    """
    from models.publication import Publication
    from services.docs_cockpit import EXT_MD, PREFIXE_CLE_MD

    publiees = {(p.projet, p.cle) for p in (await db.execute(
        select(Publication).where(Publication.cle.like(_like(PREFIXE_CLE_MD), escape="\\")))).scalars().all()}
    if not publiees:
        return set()
    regles = (await db.execute(select(RegleClassement).where(
        RegleClassement.actif.is_(True), RegleClassement.tag_depuis_sous_dossier.is_(True)))).scalars().all()
    ids: set = set()
    for regle in regles:
        docs = (await db.execute(select(Document.id, Document.chemin, Document.nom).where(
            Document.chemin.like(_like(regle.prefixe_chemin), escape="\\")))).all()
        for did, chemin, nom in docs:
            if not (nom or "").casefold().endswith(EXT_MD):
                continue
            appli = sous_dossier(chemin, regle.prefixe_chemin)
            if appli and (appli, PREFIXE_CLE_MD + nom.rsplit(".", 1)[0].casefold()) in publiees:
                ids.add(did)
    return ids
