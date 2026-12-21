/** Métadonnées des fichiers : comment elles se lisent et se saisissent à l'écran. Fonctions pures. */
import type { AvantInfos, ApresInfos, ChampRempli, GroupeInfos } from '../../api/infosFichiers'

export const LIBELLES: Record<ChampRempli, string> = {
  date: 'Date', lieu: 'Lieu', evenement: 'Évènement', tags: 'Étiquettes', personnes: 'Personnes',
}
export const nombre = (x: number) => x.toLocaleString('fr-FR')

/** « 2019-07-14 » à la précision connue : 14/07/2019, 07/2019 ou 2019. */
export function dateLisible(iso: string, precision: GroupeInfos['precision']): string {
  const [a, m, j] = iso.split('-')
  if (precision === 'annee') return a
  return precision === 'mois' ? `${m}/${a}` : `${j}/${m}/${a}`
}

/** « 14/07/2019 », « 07/2019 », « 2019 » ou la forme 2019-07-14 → celle du serveur. null = illisible. */
export function dateSaisie(texte: string): string | null {
  const t = texte.trim()
  if (/^\d{4}(-\d{2}){0,2}$/.test(t)) return t
  const m = /^(?:(?:(\d{1,2})[/.-])?(\d{1,2})[/.-])?(\d{4})$/.exec(t)
  return m ? [m[3], m[2], m[1]].filter(Boolean).map(x => x.padStart(2, '0')).join('-') : null
}

/** « Vacances, mer » → deux éléments. */
export const liste = (texte: string) => texte.split(/[,;\n]/).map(x => x.trim()).filter(Boolean)

/** Une valeur telle qu'elle est, ou sera. « — » = rien. */
export function valeurLisible(champ: ChampRempli, v: AvantInfos | ApresInfos | null): string {
  if (!v || v.valeur == null || v.valeur.length === 0) return '—'
  if (Array.isArray(v.valeur)) return v.valeur.join(', ')
  if (champ === 'date') return dateLisible(v.valeur, v.precision ?? 'jour')
  return champ === 'lieu' && v.pays ? `${v.valeur} (${v.pays})` : v.valeur
}

/** L'état d'avant, quand il change ce qu'on doit en penser. */
export function etatLisible(v: AvantInfos | null): string {
  if (!v) return ''
  if (v.etat === 'posee' && v.source === 'main') return 'saisi à la main'
  return { proposee: 'proposé', a_verifier: 'à vérifier', refusee: 'refusé' }[v.etat ?? ''] ?? ''
}
