/** Les interlocuteurs d'une transcription PLAUD : « [Participant 2] … » en tête de ligne. Même règle que le serveur. */

export interface Locuteur { cle: string; nom: string; prises: number }

export const nomsChoisis = (l: Locuteur[]): Record<string, string> =>
  Object.fromEntries(l.filter(x => x.nom).map(x => [x.cle, x.nom]))

/** Un résumé qui cite « Participant 1 » : le nom choisi, jamais dans « Participant 10 ». */
export function nommerProse(texte: string, noms: Record<string, string>): string {
  const cles = Object.keys(noms).sort((a, b) => b.length - a.length)
  if (!cles.length) return texte
  const motif = new RegExp(`(?<![\\p{L}\\p{N}_])(?:${cles.map(c => c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})(?![\\p{L}\\p{N}_])`, 'gu')
  return texte.replace(motif, m => noms[m])
}
