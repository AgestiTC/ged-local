/**
 * API — connexion par un lien reçu par mail : demande, usage du lien, mon adresse, réglage (administrateurs).
 */
import { apiClient } from './client'

export interface MonAdresse {
  /** L'option est allumée par un administrateur. */
  active: boolean
  /** L'adresse confirmée qui reçoit mes liens, ou null. */
  adresse: string | null
  /** L'adresse connue du NAS, proposée à la saisie. */
  adresse_nas: string | null
  /** Session ouverte par le compte du NAS il y a moins de 15 minutes : exigée pour changer d'adresse. */
  ajout_possible: boolean
}

export interface ReglagesConnexionMail {
  active: boolean
  compte_id: string | null
  compte_a_un_autre: boolean
  boites: { id: string; libelle: string; adresse: string }[]
  personnes: { id: string; nom: string | null; adresse: string }[]
}

export const connexionMailApi = {
  demander: (adresse: string, retour: string) =>
    apiClient.post('/auth/mail/demande', { adresse, retour }).then(() => undefined),
  /** Rend le chemin où revenir, validé par le serveur. */
  connexion: (jeton: string) =>
    apiClient.post<{ retour: string }>('/auth/mail/connexion', { jeton }).then(r => r.data.retour),
  monAdresse: () => apiClient.get<MonAdresse>('/auth/mail/adresse').then(r => r.data),
  proposer: (adresse: string) =>
    apiClient.post<{ envoye_a: string }>('/auth/mail/adresse', { adresse }).then(r => r.data.envoye_a),
  confirmer: (code: string) =>
    apiClient.post<{ adresse: string }>('/auth/mail/adresse/confirmer', { code }).then(r => r.data.adresse),
  retirer: () => apiClient.delete('/auth/mail/adresse').then(() => undefined),
  reglages: () => apiClient.get<ReglagesConnexionMail>('/auth/mail/reglages').then(r => r.data),
  regler: (active: boolean, compteId: string | null) =>
    apiClient.put<ReglagesConnexionMail>('/auth/mail/reglages', { active, compte_id: compteId }).then(r => r.data),
  retirerPersonne: (id: string) =>
    apiClient.delete<ReglagesConnexionMail>(`/auth/mail/reglages/personnes/${id}`).then(r => r.data),
}
