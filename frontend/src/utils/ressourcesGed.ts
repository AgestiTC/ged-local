/**
 * Ressources des Dossiers dans la GED (plan GED-dossiers, lot 1) — fonctions pures, testées.
 */

/** Où mène une ressource trouvée : la page de SON dossier, filtrée sur son titre. */
export function lienDossier(r: { titre: string; dossier: { slug: string } }): string {
  return `/dossiers/${encodeURIComponent(r.dossier.slug)}?chercher=${encodeURIComponent(r.titre)}`
}

export interface EtatIndexation { total: number; a_jour: number; a_indexer: number }

/** Phrase d'état sous le bouton « Indexer ce dossier ». */
export function libelleIndexation(e: EtatIndexation | null): string {
  if (!e) return ''
  if (e.total === 0) return 'Aucune ressource à indexer.'
  if (e.a_indexer === 0) return `Les ${e.total} ressources sont cherchables par le sens depuis la GED.`
  if (e.a_jour === 0) return `${e.total} ressource${e.total > 1 ? 's' : ''} pas encore indexée${e.total > 1 ? 's' : ''} : la GED ne les trouve que par leurs mots.`
  return `${e.a_jour} sur ${e.total} indexées — ${e.a_indexer} à (re)faire.`
}
