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

// ─── Épisodes de podcast (plan GED-dossiers, lot 2) ──────────────────────────────

/** « 3723 » → « 1 h 02 ». Une durée en secondes ne se lit pas. */
export function dureeLisible(s: number | null | undefined): string {
  if (!s) return ''
  const h = Math.floor(s / 3600)
  const m = Math.round((s % 3600) / 60)
  return h ? `${h} h ${String(m).padStart(2, '0')}` : `${m} min`
}

export interface EtatEpisodes {
  podcasts: number
  avec_flux: number
  sans_flux: string[]
  episodes: number
  indexes: number
  derniere_lecture: string | null
}

/** Ce que la confirmation de sortie Internet annonce, AVANT le clic. */
export function annonceLectureFlux(e: EtatEpisodes): string {
  const n = e.avec_flux
  return `Matothèque va contacter ${n} éditeur${n > 1 ? 's' : ''} de podcasts pour lire ${n > 1 ? 'leurs flux' : 'son flux'}. ` +
    'Seules les adresses des flux sortent : aucun document, aucun nom, aucun tag.'
}

/** Phrase d'état sous le bouton « Lire les flux et indexer les épisodes ». */
export function libelleEpisodes(e: EtatEpisodes | null, aujourdhui = new Date()): string {
  if (!e) return ''
  if (e.podcasts === 0) return 'Aucun podcast dans ce dossier.'
  if (e.avec_flux === 0) return `Aucun des ${e.podcasts} podcasts n’a d’adresse de flux : renseignez-la pour lire ses épisodes.`
  if (e.episodes === 0) return 'Épisodes jamais lus.'
  const jours = e.derniere_lecture
    ? Math.floor((aujourdhui.getTime() - new Date(e.derniere_lecture).getTime()) / 86_400_000) : null
  const age = jours == null ? '' : jours <= 0 ? ', lus aujourd’hui' : jours === 1 ? ', lus hier' : `, lus il y a ${jours} jours`
  return `${e.episodes} épisodes gardés${age} — ${e.indexes} cherchables par le sens.`
}

/** Phrase au-dessus d'une proposition (lot 3) : ce qui a été trouvé, et comment. */
export function libellePropositions(p: { par_le_sens: boolean; ressources: unknown[]; episodes: unknown[] }): string {
  const n = p.ressources.length + p.episodes.length
  const mode = p.par_le_sens ? '' : ' (par les mots seulement : IA locale indisponible)'
  if (n === 0) return `Rien dans vos dossiers sur ce sujet${mode}.`
  return `${n} proposition${n > 1 ? 's' : ''} de vos dossiers${mode} — rien n’est lancé sans votre clic.`
}

/**
 * Une adresse venue d'un flux ou d'une saisie n'est rendue en lien que si elle est http(s) :
 * React laisse passer `javascript:` dans un `href`. Le serveur filtre déjà ; on ne s'y fie pas seul.
 */
export function urlHttp(u: string | null | undefined): string | undefined {
  if (!u) return undefined
  try {
    const p = new URL(u)
    return p.protocol === 'http:' || p.protocol === 'https:' ? u : undefined
  } catch {
    return undefined
  }
}
