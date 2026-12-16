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
  source_conn: string | null; sous_dossier: string | null; dest_conn: string | null; dest_root: string | null; strategie: string | null
}
export interface ConnexionSeedMover { id: string | null; nom: string; type: string | null; lecture_seule: boolean }
/** `reglee` faux : rien d'autre. `erreur` non nul : SeedMover n'a pas pu être lu, seules `url` et `etat_connexion` suivent. */
export interface EtatTelechargements {
  reglee: boolean; url?: string; version?: string | null; erreur?: string | null; etat_connexion?: string
  en_pause?: boolean; file?: Transfert[]; historique?: Transfert[]; regles?: RegleRecuperation[]; connexions?: ConnexionSeedMover[]
}

export const lireEtatTelechargements = () =>
  apiClientLong.get<EtatTelechargements>('/telechargements/etat').then(r => r.data)

export interface EssaiABlanc {
  erreur: string | null
  elements: { nom: string; taille: number; destination: string; rangement_par_defaut: boolean }[]
}
export interface BilanLancement { trouves: number; ajoutes: number; deja_vus: number; deja_presents: number; erreurs: string[] }

/** Actions : chacune est un appel à l'API de SeedMover, comme son propre écran. */
export const seedmoverActions = {
  pause: (en_pause: boolean) => apiClient.post<{ en_pause: boolean }>('/telechargements/pause', { en_pause }).then(r => r.data),
  annuler: (id: number) => apiClient.post<{ id: number; statut: string }>(`/telechargements/transferts/${id}/annuler`).then(r => r.data),
  activer: (id: number, active: boolean) =>
    apiClient.put<{ id: number; active: boolean }>(`/telechargements/regles/${id}/active`, { active }).then(r => r.data),
  /** SeedMover liste la seedbox : sortie sur Internet, à confirmer avant. */
  essai: (id: number) => apiClientLong.post<EssaiABlanc>(`/telechargements/regles/${id}/essai`).then(r => r.data),
  /** SeedMover liste la seedbox et met en file : sortie sur Internet, à confirmer avant. */
  lancer: (id: number) => apiClientLong.post<BilanLancement>(`/telechargements/regles/${id}/lancer`).then(r => r.data),
}

export interface OptionsRegle {
  connexions: ConnexionSeedMover[]
  strategies: { id: string; libelle: string }[]
  /** Dossiers du plan de classement visibles depuis chaque connexion, avec le chemin vu par SeedMover. */
  destinations: { connexion: string; noeud_id: number; chemin: string; libelle: string; description: string | null }[]
  plan_vide: boolean
}
export interface RegleEnvoi {
  nom: string; source_conn: string; sous_dossier: string; filtre: string
  dest_conn: string; noeud_id: number; strategie: string; si_existe: 'skip' | 'overwrite' | 'newer' | 'rename'
}

export const seedmoverRegles = {
  options: () => apiClientLong.get<OptionsRegle>('/telechargements/regles/options').then(r => r.data),
  /** La règle est créée ARRÊTÉE : essai à blanc d'abord. */
  creer: (r: RegleEnvoi) => apiClient.post<{ id: number; active: boolean }>('/telechargements/regles', r).then(r => r.data),
  modifier: (id: number, r: RegleEnvoi) => apiClient.put<{ id: number; active: boolean }>(`/telechargements/regles/${id}`, r).then(r => r.data),
  supprimer: (id: number) => apiClient.delete(`/telechargements/regles/${id}`).then(r => r.data),
}
