"""
Partages suivis d'une source SMB — plan partages NAS, étape 3 (04/12/2026)
==========================================================================
Remplit `source_partages` DEPUIS L'INDEX, au démarrage : une ligne par partage qui a déjà des fiches,
rattachée à la source qui le lit aujourd'hui (la plus ancienne source GED de l'hôte — règle de
`file_access._source_smb`), marquée « suivie », avec la date de sa dernière synchro réussie.

Ce que ce module NE fait PAS (étape 3 = aucun changement de comportement) : il ne touche aucune fiche, ne
modifie jamais une ligne existante (un réglage de l'utilisateur n'est pas écrasé), et ne parle pas au NAS
— les partages jamais indexés viendront de la liste du NAS à l'écran (étape 6).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from logger import get_logger
from models.source import USAGE_GED, Source, SourcePartage
from services import smb_chemins

log = get_logger(__name__)


def lignes_a_creer(couples, sources: list[dict], derniers: dict, existantes: set) -> list[dict]:
    """
    Fonction PURE. `couples` : (hôte, partage) trouvés dans l'index ; `sources` : sources SMB de la GED
    [{id, hote}] DANS L'ORDRE d'ancienneté ; `derniers` : {(source_id, partage): date de dernière synchro} ;
    `existantes` : {(source_id, partage)} déjà en table. Renvoie les lignes à insérer, triées.
    """
    lectrice: dict[str, object] = {}
    for s in sources:
        lectrice.setdefault(s["hote"], s["id"])         # la plus ancienne de l'hôte gagne
    lignes = []
    for hote, partage in sorted({c for c in couples if c[0] and c[1]}):
        sid = lectrice.get(hote)
        if sid is None or (str(sid), partage) in existantes:
            continue
        lignes.append({"source_id": sid, "partage": partage, "suivi": True,
                       "dernier_sync": derniers.get((str(sid), partage))})
    return lignes


def _postgres(db: AsyncSession) -> bool:
    return db.bind.dialect.name.startswith("postgres")


async def _couples(db: AsyncSession) -> set[tuple[str, str]]:
    if _postgres(db):
        rows = (await db.execute(text(
            "SELECT DISTINCT split_part(chemin, '/', 3), split_part(chemin, '/', 4) FROM documents "
            "WHERE chemin LIKE 'smb://%'"))).all()
        return {(h, p) for h, p in rows}
    from models.document import Document
    out = set()
    for (chemin,) in (await db.execute(select(Document.chemin).where(Document.chemin.like("smb://%")))).all():
        c = smb_chemins.decouper(chemin)
        if c:
            out.add((c[0], c[1]))
    return out


async def _derniers(db: AsyncSession) -> dict[tuple[str, str], datetime]:
    if _postgres(db):
        res = (await db.execute(text(
            "SELECT parametres->>'source_id', parametres->>'partage', max(completed_at) FROM jobs "
            "WHERE type = 'sync_source' AND statut = 'completed' GROUP BY 1, 2"))).all()
        return {(sid, p): d for sid, p, d in res if sid and p}
    from models.job import Job
    out: dict = {}
    for params, fin in (await db.execute(select(Job.parametres, Job.completed_at).where(
            Job.type == "sync_source", Job.statut == "completed", Job.completed_at.is_not(None)))).all():
        cle = ((params or {}).get("source_id"), (params or {}).get("partage"))
        if cle[0] and cle[1] and (cle not in out or fin > out[cle]):
            out[cle] = fin
    return out


async def remplir_depuis_index(db: AsyncSession) -> int:
    """Crée les lignes manquantes (jamais de mise à jour). Idempotent : un second appel ne crée rien.
    Renvoie le nombre de lignes créées. Le COMMIT est à l'appelant."""
    sources = [{"id": s.id, "hote": s.hote} for s in (await db.execute(
        select(Source).where(Source.type == "smb", Source.usage == USAGE_GED, Source.hote.is_not(None))
        .order_by(Source.created_at, Source.id))).scalars().all()]
    if not sources:
        return 0
    existantes = {(str(sid), p) for sid, p in (await db.execute(
        select(SourcePartage.source_id, SourcePartage.partage))).all()}
    lignes = lignes_a_creer(await _couples(db), sources, await _derniers(db), existantes)
    if not lignes:
        return 0
    if _postgres(db):
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    # Plusieurs processus démarrent ensemble : le conflit (même source, même partage) n'est pas une erreur.
    res = await db.execute(insert(SourcePartage).values(lignes).on_conflict_do_nothing(
        index_elements=["source_id", "partage"]))
    n = res.rowcount if res.rowcount is not None and res.rowcount >= 0 else len(lignes)
    log.info("Partages suivis créés depuis l'index", nombre=n, partages=sorted(lg["partage"] for lg in lignes))
    return n
