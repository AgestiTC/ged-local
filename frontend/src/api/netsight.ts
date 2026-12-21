/**
 * API — NetSight (MATO) (/api/netsight) : les comptes, groupes et droits du NAS relevés par NetSight.
 * Administrateur seulement. Matothèque ne lit jamais DSM elle-même (plan Partages & droits).
 */
import { apiClient, apiClientLong } from './client'

export interface ReglagesNetsight {
  url: string; site_id: number; cle_definie: boolean; dernier_essai: string | null
  /** « ok », « injoignable », « refuse », « sans_cle » ou « erreur : … » ; null = pas encore essayé. */
  dernier_etat: string | null
}
export interface ReleveNetsight {
  id: string; source: 'netsight' | 'import'; releve_le: string | null; recu_le: string | null
  hostname: string | null; site_nom: string | null
  /** Faux = le module « comptes et droits » n'est pas actif sur le proxy : `raison` le dit. */
  actif: boolean; raison: string | null
  nb_comptes: number | null; nb_groupes: number | null; nb_partages: number
  /** Critères du diagnostic NetSight en alerte ; null = pas de diagnostic. */
  nb_alertes: number | null
  empreinte: string
}
export interface EtatNetsight { reglages: ReglagesNetsight | null; dernier_releve: ReleveNetsight | null }
export interface ReglagesNetsightEnvoi { url: string; site_id: number; cle?: string }
export interface EssaiNetsight extends EtatNetsight { ok: boolean; message: string }
export interface ResultatReleve { nouveau: boolean; releve: ReleveNetsight }

export const netsightApi = {
  reglages: () => apiClient.get<EtatNetsight>('/netsight/reglages').then(r => r.data),
  regler: (corps: ReglagesNetsightEnvoi) => apiClient.put<EtatNetsight>('/netsight/reglages', corps).then(r => r.data),
  oublier: () => apiClient.delete<{ supprime: boolean }>('/netsight/reglages').then(r => r.data),
  tester: () => apiClientLong.post<EssaiNetsight>('/netsight/reglages/tester').then(r => r.data),
  relever: () => apiClientLong.post<ResultatReleve>('/netsight/releve').then(r => r.data),
  importer: (fichier: File) => {
    const corps = new FormData()
    corps.append('fichier', fichier)
    return apiClientLong.post<ResultatReleve>('/netsight/releve/import', corps).then(r => r.data)
  },
  releves: (limite = 20) => apiClient.get<{ releves: ReleveNetsight[] }>('/netsight/releves', { params: { limite } }).then(r => r.data.releves),
}
