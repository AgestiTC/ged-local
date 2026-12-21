/**
 * API — PLAUD (/api/plaud) : les enregistrements reçus par OpenPlaud, leurs actions, le réglage. Administrateur seulement.
 */
import { apiClient, apiClientLong } from './client'

export interface ReglagesPlaud {
  url: string; cle_definie: boolean; actif: boolean; intervalle_minutes: number
  dernier_essai: string | null; derniere_synchro: string | null
  /** « ok », « injoignable », « cle_refusee » ou « erreur : … » ; null = pas encore essayé. */
  dernier_etat: string | null
}
export interface ReglagesPlaudEnvoi { url: string; cle?: string; actif: boolean; intervalle_minutes: number }
export interface EnregistrementPlaud {
  id: string; titre: string; enregistre_le: string | null; duree_ms: number; appareil: string | null
  statut: 'nouveau' | 'a_transcrire' | 'transcrit' | 'sans_parole' | 'erreur'; erreur: string | null
  /** Faux = supprimé dans OpenPlaud ; ce qui est ici reste. */
  presente: boolean
  document_id: string | null
  /** Vrai sans `document_id` = le document a été supprimé de la GED. */
  publie: boolean
  actions_a_valider: number
}
export interface ActionPlaud { id: string; texte: string; etat: 'proposee' | 'creee' | 'ecartee' }
export interface LocuteurPlaud { cle: string; nom: string; prises: number }
export interface PointSynthese { titre: string; texte: string; renvois: number[]; verifie: boolean }
export interface SynthesePlaud {
  accroche: string; accroche_verifiee: boolean
  indicateurs: { libelle: string; valeur: string; detail: string; renvois: number[]; verifie: boolean }[]
  sections: { titre: string; points: PointSynthese[] }[]
  decisions: { texte: string; renvois: number[]; verifie: boolean }[]
  modele: string; faite_le: string
  /** La transcription a changé depuis : à relancer. */
  depassee: boolean
}
export interface FichePlaud extends EnregistrementPlaud {
  resume: string | null; points_cles: string[]; transcription: string | null
  origine_texte: 'openplaud' | 'plaud' | 'voxtral' | 'geco' | null; langue: string | null
  actions: ActionPlaud[]; transcription_en_cours: boolean
  /** Les étiquettes de la transcription, et le nom donné à chacune ('' = aucun). */
  locuteurs: LocuteurPlaud[]
  /** La transcription par prises de parole, numérotées dès 1 ; `cle` = étiquette d'origine, null = sans interlocuteur. */
  passages: { cle: string | null; texte: string }[]
  synthese: SynthesePlaud | null; synthese_en_cours: boolean; synthese_possible: boolean
  /** Texte qui répète le même passage (fait ici ou venu d'OpenPlaud) : à refaire. */
  transcription_en_boucle: boolean
  /** Texte fait ici, où des passages manquent (« [Passage non transcrit…] ») : peut être refait. */
  transcription_a_trous: boolean
}
export interface EtatPlaud { reglages: ReglagesPlaud | null; voxtral: boolean }
export interface ListePlaud extends EtatPlaud { total: number; enregistrements: EnregistrementPlaud[]; synchro_en_cours: boolean }

const fiche = (id: string) => `/plaud/enregistrements/${id}`

export const plaudApi = {
  lister: (q: string, limite: number) =>
    apiClient.get<ListePlaud>('/plaud/enregistrements', { params: { q, limite } }).then(r => r.data),
  detail: (id: string) => apiClient.get<FichePlaud>(fiche(id)).then(r => r.data),
  /** Le son passe par Matothèque : la clé d'OpenPlaud ne va jamais dans le navigateur. */
  urlSon: (id: string) => `${apiClient.defaults.baseURL}${fiche(id)}/audio`,
  relire: (id: string) => apiClientLong.post<FichePlaud>(`${fiche(id)}/relire`).then(r => r.data),
  transcrire: (id: string) => apiClient.post<{ job_id: string }>(`${fiche(id)}/transcrire`).then(r => r.data.job_id),
  publier: (id: string) => apiClientLong.post<FichePlaud>(`${fiche(id)}/publier`).then(r => r.data),
  nommer: (id: string, noms: Record<string, string>) => apiClientLong.put<FichePlaud>(`${fiche(id)}/locuteurs`, { noms }).then(r => r.data),
  synthetiser: (id: string) => apiClient.post<{ job_id: string }>(`${fiche(id)}/synthese`).then(r => r.data.job_id),
  /** Le PDF de la fiche de réunion, téléchargé par le navigateur. */
  telechargerFiche: async (id: string, nom: string) => {
    const r = await apiClientLong.get<Blob>(`${fiche(id)}/fiche.pdf`, { responseType: 'blob' })
    const url = URL.createObjectURL(new Blob([r.data], { type: 'application/pdf' }))
    const a = document.createElement('a')
    a.href = url; a.download = `${nom.replace(/[\\/:*?"<>|]+/g, '-').trim() || 'reunion'}.pdf`; a.click()
    URL.revokeObjectURL(url)
  },
  creerTache: (action: string) => apiClientLong.post<ActionPlaud>(`/plaud/actions/${action}/tache`).then(r => r.data),
  ecarter: (action: string, ecartee: boolean) =>
    apiClient.put<ActionPlaud>(`/plaud/actions/${action}/ecartee`, { ecartee }).then(r => r.data),
  synchroniser: () => apiClient.post<{ job_id: string }>('/plaud/synchroniser').then(r => r.data.job_id),
  reglages: () => apiClient.get<EtatPlaud>('/plaud/reglages').then(r => r.data),
  regler: (corps: ReglagesPlaudEnvoi) => apiClient.put<EtatPlaud>('/plaud/reglages', corps).then(r => r.data),
  oublier: () => apiClient.delete('/plaud/reglages').then(r => r.data),
  tester: () => apiClientLong.post<EtatPlaud & { ok: boolean; message: string }>('/plaud/reglages/tester').then(r => r.data),
}
