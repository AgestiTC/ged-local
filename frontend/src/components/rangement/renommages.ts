/**
 * Rangement — regrouper les renommages encore ouverts du plan (fonctions pures).
 *
 * Trois familles qui ne se valident pas ensemble (09/12 et 13/12/2026) :
 * - les titres d'épisodes, par série (`Series/<série>/S01/…`) ;
 * - les noms parlants des films (`par = 'parlant'`), par rubrique (`Films`, `Dessins Animes`…) ;
 * - les noms de documents lus par l'IA (`par = 'document'`), par dossier.
 */
import type { PlanProposition } from '../../api/inventaire'

type Groupe = [string, number]

function trier(m: Map<string, number>): Groupe[] {
  return [...m.entries()].sort((a, b) => a[0].localeCompare(b[0], 'fr'))
}

export function regrouperRenommages(props: PlanProposition[]): { parSerie: Groupe[]; parRubrique: Groupe[]; parDossier: Groupe[] } {
  const series = new Map<string, number>()
  const rubriques = new Map<string, number>()
  const dossiers = new Map<string, number>()
  props.forEach(p => {
    if (!p.nouveau_nom || p.statut !== 'proposee') return
    const morceaux = p.chemin.split('/')
    if (p.par === 'parlant') rubriques.set(morceaux[0], (rubriques.get(morceaux[0]) ?? 0) + 1)
    else if (p.par === 'document') {
      const dossier = morceaux.slice(0, -1).join('/')
      dossiers.set(dossier, (dossiers.get(dossier) ?? 0) + 1)
    } else if (morceaux.length > 2) series.set(morceaux[1], (series.get(morceaux[1]) ?? 0) + 1)
  })
  return { parSerie: trier(series), parRubrique: trier(rubriques), parDossier: trier(dossiers) }
}

/** Ce que la ligne d'une proposition annonce, à droite de la flèche. */
export function cible(p: Pick<PlanProposition, 'nouveau_nom' | 'destination' | 'par'>): string {
  if (!p.nouveau_nom) return p.destination ?? '—'
  return p.par === 'parlant' || p.par === 'document' ? `Renommer en « ${p.nouveau_nom} »` : `${p.nouveau_nom} (renommé sur place)`
}
