/**
 * Diapos d'une présentation — brouillon d'édition
 * ===============================================
 * La visionneuse édite un brouillon { titre, texte } (les points = une ligne par puce), puis le
 * renvoie au serveur sous la forme des diapos de l'API { titre, points[] }. Fonctions pures,
 * sans état : testables sans rendu.
 */
import type { Slide } from '../api'

export interface DiapoBrouillon { titre: string; texte: string; document_id: string | null }

/** Diapos de l'API → brouillon (une ligne par point). */
export const brouillonDepuis = (slides: Slide[]): DiapoBrouillon[] =>
  slides.map(s => ({ titre: s.titre ?? '', texte: (s.points ?? []).join('\n'), document_id: s.document_id ?? null }))

/** Texte saisi → points : une ligne par point, puces « - • * » et blancs retirés, lignes vides ignorées. */
export const pointsDepuisTexte = (texte: string): string[] =>
  texte.split(/\r?\n/).map(l => l.replace(/^\s*[-•*]\s*/, '').trim()).filter(Boolean)

/** Brouillon → diapos à envoyer. */
export const diaposDepuisBrouillon = (brouillon: DiapoBrouillon[]): Slide[] =>
  brouillon.map(d => ({ titre: d.titre.trim(), points: pointsDepuisTexte(d.texte), document_id: d.document_id }))

/** Déplace la diapo `index` d'un cran (−1 = monter, +1 = descendre). Hors bornes : liste inchangée. */
export function deplacerDiapo<T>(liste: T[], index: number, delta: -1 | 1): T[] {
  const cible = index + delta
  if (index < 0 || index >= liste.length || cible < 0 || cible >= liste.length) return liste
  const copie = [...liste]
  ;[copie[index], copie[cible]] = [copie[cible], copie[index]]
  return copie
}

export const supprimerDiapo = <T,>(liste: T[], index: number): T[] => liste.filter((_, i) => i !== index)

/** Ajoute une diapo vide après `apres` (sinon en fin de liste). */
export function ajouterDiapo(liste: DiapoBrouillon[], apres?: number): DiapoBrouillon[] {
  const vide: DiapoBrouillon = { titre: '', texte: '', document_id: null }
  if (apres === undefined || apres >= liste.length - 1) return [...liste, vide]
  return [...liste.slice(0, apres + 1), vide, ...liste.slice(apres + 1)]
}
