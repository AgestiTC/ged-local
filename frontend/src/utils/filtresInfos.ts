/** Filtres « Année » et « Lieu » de la GED, et date · lieu · évènement d'une carte. Fonctions pures. */
import { dateLisible } from '../components/rangement/infosTexte'
import type { InfosConnues, SearchFilters } from '../types'

export type ChoixInfos = Pick<SearchFilters, 'annee' | 'lieu'>
export interface LieuCompte { lieu: string; pays: string | null; nb: number }

/** Tels que l'API les attend. */
export const paramsInfos = (f: ChoixInfos) => ({ annee: f.annee, lieu: f.lieu?.nom, pays: f.lieu?.pays ?? undefined })

export const cleLieu = (nom: string, pays: string | null) => `${nom}|${pays ?? ''}`

/** Les lieux par pays, la France d'abord ; noms dans l'ordre alphabétique. */
export function lieuxParPays(lieux: LieuCompte[]): { pays: string; lieux: LieuCompte[] }[] {
  const groupes = new Map<string, LieuCompte[]>()
  for (const l of lieux) {
    const pays = l.pays ?? 'Pays inconnu'
    groupes.set(pays, [...(groupes.get(pays) ?? []), l])
  }
  const rang = (p: string) => (p === 'France' ? 0 : p === 'Pays inconnu' ? 2 : 1)
  return [...groupes].map(([pays, ls]) => ({ pays, lieux: ls.sort((a, b) => a.lieu.localeCompare(b.lieu, 'fr')) }))
    .sort((a, b) => rang(a.pays) - rang(b.pays) || a.pays.localeCompare(b.pays, 'fr'))
}

/** « 14/07/2019 · Quiberon · Mariage de Léa » ; le pays seulement hors de France. */
export function infosLisibles(i?: InfosConnues | null): string {
  if (!i) return ''
  const lieu = i.lieu && (i.pays && i.pays !== 'France' ? `${i.lieu} (${i.pays})` : i.lieu)
  return [i.date && dateLisible(i.date, i.precision ?? 'jour'), lieu, i.evenement].filter(Boolean).join(' · ')
}
