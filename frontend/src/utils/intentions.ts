/**
 * Usage confié à l'AIGUILLEUR : le réglage vaut `usage:<intention>` au lieu d'un nom de modèle, et
 * c'est la passerelle qui choisit (miroir de backend/services/intentions.py).
 */
const PREFIXE = 'usage:'

/** Usages qui exigent un modèle nommé (vecteurs déjà stockés, lecture d'images). */
export const USAGES_NOMMES = ['embeddings', 'vision']

export function estIntention(modele: string | undefined | null): boolean {
  const m = (modele ?? '').trim().toLowerCase()
  return m.startsWith(PREFIXE) && m.length > PREFIXE.length
}

/** Usages dont l'intention ne porte pas le même nom chez l'AIGUILLEUR. */
const INTENTION_DE: Record<string, string> = { classement_plan: 'plan' }

/** Intention de l'AIGUILLEUR qui correspond à un usage de Matothèque. */
export function intentionDe(usage: string): string {
  const u = usage.trim().toLowerCase()
  return INTENTION_DE[u] ?? u
}

export function aliasIntention(usage: string): string {
  return PREFIXE + intentionDe(usage)
}
