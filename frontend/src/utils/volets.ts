/**
 * Deux volets côte à côte, de largeur réglable (ex. Mes mails : liste | lecture).
 * Fonctions PURES : bornes, conversion d'une position de pointeur, lecture du réglage mémorisé.
 */

export interface BornesVolet { min: number; max: number; defaut: number }

/** Largeur du volet de gauche, en % de la zone, ramenée dans les bornes (valeur illisible → défaut). */
export function bornerPourcent(p: number, b: BornesVolet): number {
  if (!Number.isFinite(p)) return b.defaut
  return Math.round(Math.min(b.max, Math.max(b.min, p)) * 10) / 10
}

/** Position horizontale du pointeur → largeur du volet de gauche (en %), bornée. */
export function pourcentDepuisPointeur(x: number, gauche: number, largeur: number, b: BornesVolet): number {
  if (!(largeur > 0)) return b.defaut
  return bornerPourcent(((x - gauche) / largeur) * 100, b)
}

/** Réglage mémorisé (texte du stockage local) → largeur bornée ; absent ou illisible → défaut. */
export function lirePourcent(brut: string | null | undefined, b: BornesVolet): number {
  if (brut == null || brut.trim() === '') return b.defaut
  return bornerPourcent(Number(brut), b)
}
