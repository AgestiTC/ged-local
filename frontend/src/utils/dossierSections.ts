/**
 * Dossiers thématiques — décisions pures des sections et sous-dossiers (25/11/2026)
 * ================================================================================
 * Plan `docs/plan-dossiers-import-sous-dossier-geco.md` :
 * - le dossier où ranger les NOUVELLES entrées, mémorisé par dossier (étape 2) ;
 * - le glisser-déposer d'une SECTION entière, distinct de celui d'une ressource (étape 6) ;
 * - la validation d'un nouveau titre de dossier (étape 7) ;
 * - le libellé du bouton « Analyser » selon le bouton IA LOCAL / IA GECO (étape 4).
 * Aucun état React ici : tout est testable sans rendu.
 */
import type { EtatIa } from './iaDestination'

// ─── Où ranger les nouvelles entrées ─────────────────────────────────────────

const PREFIXE = 'matotheque.dossier.destination:'

/** Stockage minimal (localStorage en vrai, un objet en test). */
export interface Stockage {
  getItem(cle: string): string | null
  setItem(cle: string, valeur: string): void
  removeItem(cle: string): void
}

function stockageNavigateur(): Stockage | null {
  try { return typeof window !== 'undefined' ? window.localStorage : null } catch { return null }
}

/**
 * Dossier où ranger les nouvelles entrées de `slug`. Rend le choix mémorisé s'il fait TOUJOURS partie
 * des destinations possibles (le sous-dossier peut avoir été supprimé ou déplacé), sinon `slug` lui-même.
 */
export function lireDestination(slug: string, possibles: readonly string[], stockage = stockageNavigateur()): string {
  let lu: string | null = null
  try { lu = stockage?.getItem(PREFIXE + slug) ?? null } catch { lu = null }
  return lu && lu !== slug && possibles.includes(lu) ? lu : slug
}

/** Mémorise le choix ; revenir au dossier lui-même efface la clé (rien à retenir). */
export function memoriserDestination(slug: string, destination: string, stockage = stockageNavigateur()): void {
  try {
    if (!destination || destination === slug) stockage?.removeItem(PREFIXE + slug)
    else stockage?.setItem(PREFIXE + slug, destination)
  } catch { /* navigation privée, quota : le choix vaut pour la page ouverte */ }
}

/** Message de fin d'import : distingue AJOUTÉ de COMPLÉTÉ, et nomme le sous-dossier quand il y en a un. */
export function messageImport(r: { ajoutees: number; completees: number; ignorees: number },
  destination?: { titre: string } | null): string {
  const parts: string[] = []
  if (r.ajoutees) parts.push(`${r.ajoutees} ajoutée(s)${destination ? ` dans « ${destination.titre} »` : ''}`)
  if (r.completees) parts.push(`${r.completees} complétée(s) (lien renseigné)`)
  if (r.ignorees) parts.push(`${r.ignorees} déjà présente(s)`)
  return parts.join(' · ') || 'Rien à importer'
}

// ─── Glisser une section ─────────────────────────────────────────────────────

/** Type MIME du glissé d'une SECTION : une ressource glisse en `text/plain` (son id). */
export const TYPE_GLISSE_SECTION = 'application/x-matotheque-section'

/** Le glissé en cours est-il une section (et pas une ressource) ? */
export function estGlisseSection(types: readonly string[] | DOMStringList | null | undefined): boolean {
  if (!types) return false
  return Array.from(types as ArrayLike<string>).includes(TYPE_GLISSE_SECTION)
}

/** Question de confirmation avant de déplacer une section entière. */
export function questionDeplacerSection(groupe: string, nb: number, destination: string): string {
  return `Déplacer ${nb > 1 ? `les ${nb} ressources` : 'la ressource'} de la section « ${groupe} » `
    + `vers « ${destination} » ? (les archivées suivent aussi)`
}

// ─── Renommer un dossier ─────────────────────────────────────────────────────

export const TITRE_MAX = 200

/** Titre à enregistrer, ou null s'il est refusé (vide, trop long, ou inchangé). */
export function titreARenommer(saisie: string, actuel: string): string | null {
  const t = saisie.replace(/\s+/g, ' ').trim()
  if (!t || t.length > TITRE_MAX || t === actuel.trim()) return null
  return t
}

/**
 * Pourquoi un enregistrement a échoué, en clair. Le 26/11/2026, un renommage tombé pendant un
 * redéploiement (backend qui redémarre → 502) s'affichait « Renommage impossible », sans plus :
 * on croyait la fonction cassée alors qu'il suffisait de réessayer.
 */
export function motifEchecEnregistrement(e: unknown): string {
  const reponse = (e as { response?: { status?: number; data?: { detail?: unknown } } } | null)?.response
  if (!reponse) return 'Serveur injoignable (réseau, ou redémarrage en cours) — réessaie dans quelques secondes.'
  if (reponse.status && [502, 503, 504].includes(reponse.status)) {
    return 'Le serveur redémarre (mise à jour en cours ?) — réessaie dans quelques secondes.'
  }
  const detail = reponse.data?.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (reponse.status === 500) return 'Erreur du serveur (500) — réessaie dans quelques secondes ; si ça persiste, voir les journaux.'
  return `Enregistrement refusé (erreur ${reponse.status ?? 'inconnue'}).`
}

// ─── Bouton « Analyser » ─────────────────────────────────────────────────────

/**
 * Où part l'analyse d'un texte collé ? Le SERVEUR décide (seul un administrateur part chez GECO en
 * « Auto ») ; l'écran ne fait que l'annoncer. Jamais une raison de désactiver le bouton.
 */
export function libelleAnalyse(destination: EtatIa, admin: boolean): { bouton: string; mention: string; internet: boolean } {
  if (destination === 'geco' && admin) {
    return {
      bouton: 'Analyser (IA GECO — internet)', internet: true,
      mention: 'Le texte collé part par internet chez GECO, qui ne fait qu\'en extraire les ressources — aucune URL inventée.',
    }
  }
  return {
    bouton: 'Analyser (IA locale)', internet: false,
    mention: 'L\'IA locale ne fait qu\'extraire ce que tu colles — aucune URL inventée.',
  }
}
