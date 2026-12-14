/**
 * API — Notes reMarkable (/api/remarkable) : la tablette, ses notes, leur transcription. Administrateur seulement.
 */
import { apiClient, apiClientLong } from './client'

export interface AppareilRemarkable {
  nom: string; adresse: string; port: number; mot_de_passe_defini: boolean; cle_connue: boolean
  actif: boolean; intervalle_minutes: number
  dernier_essai: string | null; derniere_synchro: string | null
  /** « ok », « en_veille » ou « erreur : … » ; null = jamais essayée. */
  dernier_etat: string | null
}
export interface AppareilReglage {
  nom: string; adresse: string; port: number; mot_de_passe?: string; actif: boolean; intervalle_minutes: number
}
export interface NoteRemarkable {
  id: string; nom: string; dossier: string | null; type: string; origine: 'tablette' | 'depot'; nb_pages: number
  modifie_tablette: string | null; statut: 'nouvelle' | 'rendue' | 'transcrite' | 'erreur'; erreur: string | null
  suivie: boolean; presente: boolean; document_id: string | null
  pages_lues: number; pages_corrigees: number; pages_a_revoir: number; pages_a_verifier: number; rangement: 'boite' | 'range' | null
}
export interface PageRemarkable {
  numero: number; vide: boolean; lue: boolean; texte: string; texte_brut: string | null; corrigee: boolean
  /** Correction mise de côté : la page a changé sur la tablette depuis. */
  texte_precedent: string | null
  modele: string | null; empreinte: string
  /** Pourquoi la page est « à vérifier » (deux lectures qui divergent) ; null = rien à signaler, ou déjà vérifiée. */
  doute: string | null
  texte_relu: string | null; modele_relu: string | null
}
export interface NoteDetail extends NoteRemarkable { pages: PageRemarkable[] }
export interface ListeRemarkable { notes: NoteRemarkable[]; appareil: AppareilRemarkable | null; synchro_en_cours: boolean }
export interface EssaiTablette {
  ok: boolean; en_veille?: boolean; cle_changee?: boolean; message: string; appareil: AppareilRemarkable | null
}

export const remarkableApi = {
  lister: () => apiClient.get<ListeRemarkable>('/remarkable/notes').then(r => r.data),
  detail: (id: string) => apiClient.get<NoteDetail>(`/remarkable/notes/${id}`).then(r => r.data),
  suivre: (id: string, suivie: boolean) => apiClient.patch(`/remarkable/notes/${id}`, { suivie }).then(r => r.data),
  retirer: (id: string) => apiClient.delete(`/remarkable/notes/${id}`).then(r => r.data),
  /** L'empreinte change avec la page : le navigateur peut garder l'image sans jamais montrer l'ancienne. */
  urlImage: (id: string, p: Pick<PageRemarkable, 'numero' | 'empreinte'>) =>
    `${apiClient.defaults.baseURL}/remarkable/notes/${id}/pages/${p.numero}/image?v=${p.empreinte}`,
  /** null = revenir à ce que l'IA a lu. */
  corriger: (id: string, numero: number, texte: string | null) =>
    apiClient.put<{ texte: string; corrigee: boolean }>(`/remarkable/notes/${id}/pages/${numero}`, { texte }).then(r => r.data),
  /** L'utilisateur a relu la page : la marque « à vérifier » s'en va, le texte ne change pas. */
  verifiee: (id: string, numero: number) => apiClient.post(`/remarkable/notes/${id}/pages/${numero}/verifiee`).then(r => r.data),
  proposerCorrection: (id: string, numero: number) =>
    apiClient.post<{ job_id: string }>(`/remarkable/notes/${id}/pages/${numero}/proposer-correction`).then(r => r.data.job_id),
  lire: (id: string, tout = false) =>
    apiClient.post<{ job_id: string | null; message: string }>(`/remarkable/notes/${id}/lire`, { tout }).then(r => r.data),
  ranger: (id: string) => apiClient.post<{ scan_id: string }>(`/remarkable/notes/${id}/ranger`).then(r => r.data),
  synchroniser: () => apiClient.post<{ job_id: string }>('/remarkable/synchroniser').then(r => r.data.job_id),
  /** Ajoute un PDF ou un EPUB de la GED sur la tablette : à confirmer avant, son écran se recharge. */
  envoyer: (documentId: string) =>
    apiClient.post<{ job_id: string }>(`/remarkable/envoyer/${documentId}`).then(r => r.data.job_id),
  deposer: (fichier: File) => {
    const corps = new FormData()
    corps.append('fichier', fichier)
    return apiClientLong.post<{ id: string; statut: string; erreur: string | null }>('/remarkable/deposer', corps,
      { headers: { 'Content-Type': 'multipart/form-data' } }).then(r => r.data)
  },
  appareil: () => apiClient.get<{ appareil: AppareilRemarkable | null }>('/remarkable/appareil').then(r => r.data.appareil),
  regler: (body: AppareilReglage) =>
    apiClient.put<{ appareil: AppareilRemarkable }>('/remarkable/appareil', body).then(r => r.data.appareil),
  oublier: () => apiClient.delete('/remarkable/appareil').then(r => r.data),
  tester: () => apiClientLong.post<EssaiTablette>('/remarkable/appareil/tester').then(r => r.data),
  oublierCle: () => apiClient.post('/remarkable/appareil/oublier-cle').then(r => r.data),
}
