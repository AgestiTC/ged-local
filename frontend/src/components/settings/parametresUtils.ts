/**
 * Utilitaires de la page Paramètres (formatage, libellés, recommandation de modèles)
 * Extrait de pages/SettingsPage.tsx (plan cohérence-structure, étape 17) : déplacement mécanique, sans changement de comportement.
 */


export function extractApiError(e: unknown): string {
  if (e && typeof e === 'object') {
    const axiosError = e as { response?: { data?: { detail?: string } }; message?: string }
    if (axiosError.response?.data?.detail) return axiosError.response.data.detail
    if (axiosError.message) return axiosError.message
  }
  return 'Erreur inconnue'
}


export function formatBytes(octets: number): string {
  if (octets < 1024) return `${octets} o`
  if (octets < 1024 * 1024) return `${(octets / 1024).toFixed(0)} Ko`
  if (octets < 1024 * 1024 * 1024) return `${(octets / (1024 * 1024)).toFixed(1)} Mo`
  return `${(octets / (1024 * 1024 * 1024)).toFixed(2)} Go`
}

export const STATUT_LABELS: Record<string, { label: string; color: string }> = {
  enriched: { label: 'Enrichis', color: 'text-green-600 bg-green-50' },
  extracted: { label: 'Extraits', color: 'text-blue-600 bg-blue-50' },
  pending: { label: 'En attente', color: 'text-yellow-600 bg-yellow-50' },
  error: { label: 'Erreurs', color: 'text-red-600 bg-red-50' },
}


// ── Catégories de prompts ─────────────────────────────────────────────────────

export const CATEGORIES_PROMPT: Record<string, string> = {
  rapport: 'Rapport',
  classement: 'Classement',
  extraction: 'Extraction',
  analyse: 'Analyse',
  comparatif: 'Tableau comparatif',
  reference: 'Documents de référence (CCTP…)',
}

// ── Formulaire de prompt ──────────────────────────────────────────────────────

export interface PromptFormData {
  nom: string
  description: string
  prompt_text: string
  categorie: string
  modele_prefere: string
}

export const PROMPT_VIDE: PromptFormData = { nom: '', description: '', prompt_text: '', categorie: '', modele_prefere: '' }

/**
 * Recommande, parmi les modèles INSTALLÉS, le meilleur pour chaque rôle — 100% local
 * (heuristiques nom + taille, aucun réseau). `update === null` = hors registre (import perso).
 */
export type ModeleLite = { name: string; size: number; update?: boolean | null }
export function recommanderModeles(models: ModeleLite[]) {
  const E = models.map(m => {
    const n = m.name.toLowerCase()
    return {
      name: m.name,
      gb: m.size / 1e9,
      embed: /embed/.test(n),
      vision: /(^|[^a-z])vl([^a-z]|$)|vision|llava|ocr|minicpm-v|moondream|qwen2\.?5vl/.test(n),
      creatif: /abliterat|dolphin|uncensored|uncensured|mythos|roleplay|(^|[^a-z])rp([^a-z]|$)/.test(n) || m.update === null,
    }
  })
  const textes = E.filter(m => !m.embed && !m.vision)
  const parGrand = (a: typeof E[0], b: typeof E[0]) => b.gb - a.gb
  const parPetit = (a: typeof E[0], b: typeof E[0]) => a.gb - b.gb
  const first = <T,>(arr: T[]) => (arr.length ? arr[0] : null)
  return {
    raisonnement: first([...textes].sort(parGrand)),
    rapide: first([...textes.filter(m => m.gb >= 3 && m.gb <= 14 && !m.creatif)].sort(parPetit)) ?? first([...textes].sort(parPetit)),
    embeddings: first([...E.filter(m => m.embed)].sort(parGrand)),
    vision: first([...E.filter(m => m.vision)].sort(parGrand)),
    creatif: first([...E.filter(m => m.creatif && !m.embed && !m.vision)].sort(parGrand)),
  }
}
