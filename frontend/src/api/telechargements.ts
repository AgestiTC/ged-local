/**
 * API — Téléchargements (/api/telechargements) : Matothèque pilote SeedMover par son API. Administrateur seulement.
 */
import { apiClient, apiClientLong } from './client'

export interface ReglagesSeedMover {
  url: string; mode: 'compte' | 'jeton'; compte: string | null
  secret_defini: boolean; session_ouverte: boolean; version: string | null
  dernier_essai: string | null
  /** « ok », « injoignable », « refuse », « trop_de_connexions » ou « erreur : … » ; null = pas encore essayé. */
  dernier_etat: string | null
}
export interface ReglagesSeedMoverEnvoi { url: string; mode: 'compte' | 'jeton'; compte?: string | null; secret?: string }
export interface EtatSeedMover { reglages: ReglagesSeedMover | null }

export const telechargementsApi = {
  reglages: () => apiClient.get<EtatSeedMover>('/telechargements/reglages').then(r => r.data),
  regler: (corps: ReglagesSeedMoverEnvoi) => apiClient.put<EtatSeedMover>('/telechargements/reglages', corps).then(r => r.data),
  oublier: () => apiClient.delete('/telechargements/reglages').then(r => r.data),
  tester: () => apiClientLong.post<EtatSeedMover & { ok: boolean; message: string }>('/telechargements/reglages/tester').then(r => r.data),
}
