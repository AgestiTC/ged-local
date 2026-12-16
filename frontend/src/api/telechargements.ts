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

export type StatutTransfert = 'queued' | 'running' | 'paused' | 'done' | 'cancelled' | 'error'
export interface Transfert {
  id: number; nom: string; statut: StatutTransfert | string
  source: string | null; destination: string | null; chemin_destination: string | null
  octets_faits: number; octets_total: number
  mis_en_file: string | null; debut: string | null; fin: string | null; erreur: string | null
}
export interface RegleRecuperation {
  id: number; nom: string; active: boolean; source: string | null; filtre: string | null
  destination: string; si_existe: string | null; deja_vus: number
}
export interface ConnexionSeedMover { id: string | null; nom: string; type: string | null; lecture_seule: boolean }
/** `reglee` faux : rien d'autre. `erreur` non nul : SeedMover n'a pas pu être lu, seules `url` et `etat_connexion` suivent. */
export interface EtatTelechargements {
  reglee: boolean; url?: string; version?: string | null; erreur?: string | null; etat_connexion?: string
  en_pause?: boolean; file?: Transfert[]; historique?: Transfert[]; regles?: RegleRecuperation[]; connexions?: ConnexionSeedMover[]
}

export const lireEtatTelechargements = () =>
  apiClientLong.get<EtatTelechargements>('/telechargements/etat').then(r => r.data)
