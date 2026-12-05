/**
 * Retrouver le dossier « Devenir parent » par ce qu'il EST (son origine de seed), jamais par un slug écrit en dur :
 * le slug appartient à la donnée, il peut être renommé ou ne pas exister encore (dossier pas installé).
 */
export const ORIGINE_DOSSIER_PARENTS = 'seed:devenir-parent'

/** Slug du dossier Parents parmi les dossiers racines, ou null s'il n'est pas installé. */
export function slugDossierParents(dossiers: ReadonlyArray<{ slug: string; origine: string }>): string | null {
  return dossiers.find(d => d.origine === ORIGINE_DOSSIER_PARENTS)?.slug ?? null
}
