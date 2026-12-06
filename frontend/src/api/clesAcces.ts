/**
 * API — Clés d'accès (passkeys) : connexion, et « Mes clés » de la personne connectée.
 */
import { apiClient } from './client'
import type { OptionsConnexion, OptionsCreation, ReponseCle } from '../utils/clesAcces'

export interface CleAcces {
  id: string
  nom: string
  creee: string | null
  derniere_utilisation: string | null
}

export interface MesCles {
  cles: CleAcces[]
  maximum: number
  /** Session ouverte par le compte du NAS il y a moins de 15 minutes : exigée pour ajouter une clé. */
  ajout_possible: boolean
}

export const clesAccesApi = {
  optionsConnexion: (retour: string) =>
    apiClient.post<{ publicKey: OptionsConnexion }>('/auth/cle/options', { retour }).then(r => r.data.publicKey),
  /** Rend le chemin où revenir, validé par le serveur. */
  connexion: (credential: ReponseCle) =>
    apiClient.post<{ retour: string }>('/auth/cle/connexion', { credential }).then(r => r.data.retour),
  lister: () => apiClient.get<MesCles>('/auth/cles').then(r => r.data),
  optionsAjout: () => apiClient.post<{ publicKey: OptionsCreation }>('/auth/cles/options').then(r => r.data.publicKey),
  ajouter: (nom: string, credential: ReponseCle) =>
    apiClient.post<CleAcces>('/auth/cles', { nom, credential }).then(r => r.data),
  renommer: (id: string, nom: string) => apiClient.patch<CleAcces>(`/auth/cles/${id}`, { nom }).then(r => r.data),
  retirer: (id: string) => apiClient.delete(`/auth/cles/${id}`).then(() => undefined),
}
