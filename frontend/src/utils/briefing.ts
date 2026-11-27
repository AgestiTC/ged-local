/**
 * Briefing « tasse de café » (plan mails/agenda, D8) — petites fonctions PURES de l'affichage.
 */
import type { Briefing, BriefingSource } from '../api'

const LIBELLES: Record<BriefingSource['type'], string> = {
  rdv: 'Rendez-vous',
  anniversaire: 'Anniversaires',
  tache: 'Tâches',
  mail: 'Mails prioritaires',
  jalon: 'Dossiers',
}

export interface GroupeSources {
  type: BriefingSource['type']
  libelle: string
  items: BriefingSource[]
}

/** Les sources regroupées par type, dans l'ordre du briefing (rendez-vous d'abord). */
export function grouperSources(sources: BriefingSource[]): GroupeSources[] {
  const groupes: GroupeSources[] = []
  for (const s of sources) {
    let g = groupes.find(x => x.type === s.type)
    if (!g) {
      g = { type: s.type, libelle: LIBELLES[s.type] ?? s.type, items: [] }
      groupes.push(g)
    }
    g.items.push(s)
  }
  return groupes
}

/** « Préparé à 6 h 12 par l'IA locale » / « Sans IA (6 h 12) : IA indisponible » / « Pas encore préparé… ». */
export function originePreparation(b: Pick<Briefing, 'par' | 'repli' | 'cree_le'>): string {
  const heure = b.cree_le
    ? new Date(b.cree_le).toLocaleTimeString('fr-FR', { hour: 'numeric', minute: '2-digit', timeZone: 'Europe/Paris' })
      .replace(':', ' h ')
    : null
  if (b.par === 'ia') return `Préparé${heure ? ` à ${heure}` : ''} par l'IA locale`
  if (!b.cree_le) return 'Pas encore préparé aujourd’hui : les faits du moment, sans IA'
  return `Sans IA${heure ? ` (${heure})` : ''}${b.repli ? ` : ${b.repli}` : ''}`
}
