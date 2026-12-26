/**
 * API — Tiers et factures (plan docs/plan-factures-tiers.md, étape 1 : le registre, admin).
 */
import { apiClient } from './client'

export type VoieTiers = 'mail' | 'depot' | 'portail'

export interface Tiers {
  id: string
  nom: string
  categorie: string
  voies: VoieTiers[]
  expediteurs: string[]
  dossier_cible: string | null
  periodicite: string | null
  proprietaire_id: string | null
  actif: boolean
}
export type TiersIn = Omit<Tiers, 'id'>

export interface ListeTiers {
  tiers: Tiers[]
  categories: string[]
  voies: VoieTiers[]
  periodicites: string[]
}

export const tiersApi = {
  lister: () => apiClient.get<ListeTiers>('/tiers').then(r => r.data),
  creer: (t: TiersIn) => apiClient.post<Tiers>('/tiers', t).then(r => r.data),
  modifier: (id: string, t: TiersIn) => apiClient.put<Tiers>(`/tiers/${id}`, t).then(r => r.data),
  supprimer: (id: string) => apiClient.delete<{ supprime: boolean }>(`/tiers/${id}`).then(r => r.data),
}
