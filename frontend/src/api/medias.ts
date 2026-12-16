/**
 * API — Recherche de médias (/api/medias) : Matothèque pilote lycostorrent par son API. Administrateur seulement.
 * La recherche fait sortir lycostorrent sur Internet : l'écran demande la confirmation Internet avant `lancer` et avant `envoyer`.
 */
import { apiClient, apiClientLong } from './client'

export interface ReglagesLyco {
  url: string; cle_definie: boolean; nb_trackers: number | null; dernier_essai: string | null
  /** « ok », « injoignable », « refuse » ou « erreur : … » ; null = pas encore essayé. */
  dernier_etat: string | null
}
export interface EtatLyco { reglages: ReglagesLyco | null }
export interface ReglagesLycoEnvoi { url: string; cle?: string }

/** Catégories proposées : jamais « adult » (D7), que le serveur refuserait de toute façon. */
export type CategorieMedia = 'video' | 'music' | 'game' | 'app' | 'other'
export interface TrackerLyco { id: string; label: string }
export interface RechercheEnvoi { q: string; cat: CategorieMedia | null; trackers: string[] }

export interface ClientTorrent { id: string; label: string; provider: string }
/** L'envoi ne porte JAMAIS le lien : le serveur le relit chez lycostorrent à partir de la recherche et du guid. */
export interface EnvoiClient { cle: string; guid: string; client_id: string; categorie?: string }

export interface ResultatMedia {
  titre: string; lien: string | null; info_url: string | null; guid: string | null
  taille: number; sources: number; clients: number; date: string | null; date_ts: number
  indexeur: string | null; facettes: Record<string, unknown>
  /** null : Plex non réglé ou injoignable (ou résultat qui n'est ni un film ni une série). */
  deja_possede: boolean | null
  /** « film » ou « serie » quand deja_possede est vrai. */
  possede_type: 'film' | 'serie' | null
}
export interface LectureRecherche {
  statut: 'en_cours' | 'terminee' | 'erreur' | 'inconnue'
  resultats: ResultatMedia[]; adultes_masques: number
  plex: 'ok' | 'non_configure' | 'indisponible' | 'en_attente' | null
}

export const mediasApi = {
  reglages: () => apiClient.get<EtatLyco>('/medias/reglages').then(r => r.data),
  regler: (corps: ReglagesLycoEnvoi) => apiClient.put<EtatLyco>('/medias/reglages', corps).then(r => r.data),
  oublier: () => apiClient.delete('/medias/reglages').then(r => r.data),
  tester: () => apiClientLong.post<EtatLyco & { ok: boolean; message: string }>('/medias/reglages/tester').then(r => r.data),
  trackers: () => apiClientLong.get<{ trackers: TrackerLyco[] }>('/medias/trackers').then(r => r.data),
  lancer: (corps: RechercheEnvoi) => apiClientLong.post<{ cle: string | null; aucun_tracker: boolean }>('/medias/recherche', corps).then(r => r.data),
  clients: () => apiClientLong.get<{ clients: ClientTorrent[] }>('/medias/clients').then(r => r.data),
  envoyer: (corps: EnvoiClient) => apiClientLong.post<{ envoye: boolean; client: string }>('/medias/envoi', corps).then(r => r.data),
  lire: (cle: string) => apiClientLong.get<LectureRecherche>(`/medias/recherche/${encodeURIComponent(cle)}`).then(r => r.data),
}
