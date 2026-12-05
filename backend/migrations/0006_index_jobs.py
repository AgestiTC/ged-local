"""
Index de la table `jobs` (audit du 18/09/2026). `document_id` était filtré partout (anti-double-clic,
historique d'un doc, compteur d'échecs répétés) SANS index ; la boucle du worker trie les `pending` par
`created_at` sans index non plus. Table de quelques milliers de lignes : un CREATE INDEX simple tient sous
le `lock_timeout` ; s'il est reporté, la migration sera rejouée au prochain démarrage.
"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0006_index_jobs"
DESCRIPTION = "Quatre index sur jobs"
POSTGRES_SEULEMENT = True

DDL = (
    "CREATE INDEX IF NOT EXISTS idx_jobs_doc_type_statut ON jobs (document_id, type, statut)",
    "CREATE INDEX IF NOT EXISTS idx_jobs_statut_type_created ON jobs (statut, type, created_at)",
    # Liste « Tâches » (sans filtre, triée par date, sondée toutes les 2,5 s par onglet
    # ouvert) : aucun index ne servait ce tri → parcours complet à chaque sondage, d'autant
    # plus lourd que l'historique n'est purgé qu'à la main (audit du 28/09/2026, M5).
    "CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs (created_at DESC)",
    # Échecs récents du badge « Tâches » (GET /api/jobs/summary) : index partiel, minuscule.
    "CREATE INDEX IF NOT EXISTS idx_jobs_failed_completed ON jobs (completed_at) WHERE statut = 'failed'",
)


async def appliquer(ctx: "Contexte") -> None:
    """Une transaction par instruction : le report de l'une n'empêche pas les autres."""
    await ctx.ddl_unitaires(list(DDL))
