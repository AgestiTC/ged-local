/**
 * Secrets de la configuration (Paramètres) — un secret ne revient JAMAIS du backend : il renvoie
 * `{ valeur: '••••••••', defini: true }`. Sans le dire, un champ vide se lit « rien n'est enregistré »
 * et l'on ressaisit un jeton déjà en base (constaté sur `ha_token`, v1.84.3 ; étendu le 24/11/2026 aux
 * autres secrets). Fonctions PURES, testées.
 */

/** Les secrets saisis dans Paramètres (même liste que `runtime_config.SECRET_KEYS`, hors OIDC qui a son écran). */
export const SECRETS_CONFIG = [
  'bookstack_token_secret', 'huggingface_token', 'huggingface_password', 'gdrive_client_secret',
  'dropbox_app_secret', 'transcription_api_key', 'ha_token', 'plex_token',
] as const

/** Le texte d'aide du champ : « enregistré » s'il l'est, sinon l'aide habituelle. */
export function placeholderSecret(defini: boolean | undefined, siAbsent: string): string {
  return defini ? '•••••••• enregistré — laisse vide pour le conserver' : siAbsent
}

/** Après un enregistrement réussi : chaque secret SAISI est désormais défini, et son champ est vidé
 * (le garder affiché laisserait croire qu'il sera renvoyé, et un second clic le réécrirait). */
export function apresEnregistrementSecrets<C extends object>(
  config: C, definis: Record<string, boolean>,
): { config: C; definis: Record<string, boolean> } {
  const nouveauxDefinis = { ...definis }
  const nouvelleConfig: Record<string, unknown> = { ...(config as Record<string, unknown>) }
  SECRETS_CONFIG.forEach(cle => {
    const v = (config as Record<string, unknown>)[cle]
    if (typeof v === 'string' && v.trim()) {
      nouveauxDefinis[cle] = true
      nouvelleConfig[cle] = ''
    }
  })
  return { config: nouvelleConfig as C, definis: nouveauxDefinis }
}
