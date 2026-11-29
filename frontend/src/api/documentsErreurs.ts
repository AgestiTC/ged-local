/**
 * API « Documents en erreur » (Paramètres › Maintenance, 28/11/2026) — /api/documents/maintenance/erreurs*.
 */
import { apiClient } from './client'

export type CauseErreur =
  | 'fichier_nul' | 'menace' | 'delai' | 'injoignable' | 'introuvable' | 'refus' | 'sans_message' | 'autre'

export interface GroupeCause {
  cle: CauseErreur
  libelle: string
  conseil: string
  nombre: number
  dossiers: { dossier: string; nombre: number }[]
}

export interface ResumeErreurs { total: number; causes: GroupeCause[] }

export interface DocumentEnErreur {
  id: string
  nom: string
  chemin: string
  erreur: string | null
  cause: CauseErreur
  taille_octets: number | null
  maj: string | null
}

export interface FiltreErreurs { cause?: CauseErreur; dossier?: string }

export const documentsErreursApi = {
  resume: () =>
    apiClient.get<ResumeErreurs>('/documents/maintenance/erreurs/resume').then(r => r.data),
  lister: (filtre: FiltreErreurs, offset = 0, limit = 100) =>
    apiClient.get<{ total: number; items: DocumentEnErreur[] }>('/documents/maintenance/erreurs',
      { params: { ...filtre, offset, limit } }).then(r => r.data),
  relancer: (filtre: FiltreErreurs) =>
    apiClient.post<{ relances: number; deja_en_file: number }>('/documents/maintenance/erreurs/relancer', filtre)
      .then(r => r.data),
  /** Télécharge le CSV du groupe (par l'API : la session suit, contrairement à un simple lien). */
  exporterCsv: async (filtre: FiltreErreurs): Promise<void> => {
    const r = await apiClient.get('/documents/maintenance/erreurs.csv', { params: filtre, responseType: 'blob' })
    const url = URL.createObjectURL(new Blob([r.data], { type: 'text/csv;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `documents-en-erreur${filtre.cause ? `-${filtre.cause}` : ''}.csv`
    a.click()
    URL.revokeObjectURL(url)
  },
}
