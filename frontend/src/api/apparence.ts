/** API — Apparence de chaque personne : barre ou menu, thème des saisons (/api/apparence, plan thèmes étape 6). */
import { apiClient } from './client'

/** Forme du serveur (snake_case) ; le store de l'écran la traduit (`themeFixe`). */
export interface PreferencesServeur {
  disposition: 'haut' | 'lateral'
  mode: 'calendrier' | 'fixe'
  theme_fixe: string
  plages: Record<string, unknown>
  frise: boolean
  animations: boolean
  /** Absent chez un serveur plus ancien : l'écran retombe sur « allumé ». */
  scenes?: boolean
}
export interface ChoixIaTheme { jour: string; theme: string; raison: string; par?: 'ia' | 'calendrier' }
export interface EtatApparence {
  /** null : la personne suit le défaut de la maison. */
  preferences: PreferencesServeur | null
  defaut: PreferencesServeur
  choix_ia: ChoixIaTheme | null
  peut_admin: boolean
}

export const apparenceApi = {
  lire: () => apiClient.get<EtatApparence>('/apparence').then(r => r.data),
  enregistrer: (p: PreferencesServeur) => apiClient.put<{ preferences: PreferencesServeur }>('/apparence', p).then(r => r.data),
  revenirAuDefaut: () => apiClient.delete<{ preferences: null }>('/apparence').then(r => r.data),
  fixerDefaut: (p: PreferencesServeur) => apiClient.put<{ defaut: PreferencesServeur }>('/apparence/defaut', p).then(r => r.data),
}
