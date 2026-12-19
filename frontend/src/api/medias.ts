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

/** Étape 7b — Nouveautés, Découvrir, Veille. Un torrent ne porte JAMAIS son lien (sauf un magnet) : `guid` est un identifiant du serveur. */
export type PlexEtat = 'ok' | 'non_configure' | 'indisponible' | 'en_attente' | null
export type TypeMedia = 'movie' | 'tv'
export interface TorrentCatalogue extends ResultatMedia { badges: string[] }
export interface ModuleNouveautes { id: string; label: string; media_type: TypeMedia | null }
export interface GroupeNouveautes {
  titre: string; annee: number | null; media_type: TypeMedia | null; tmdb_id: number | null; artiste: string | null
  sources: number; deja_possede: boolean | null; possede_type: 'film' | 'serie' | null
  torrents: TorrentCatalogue[]
}
export interface LectureNouveautes { groupes: GroupeNouveautes[]; trackers_en_erreur: string[]; plex: PlexEtat }
export interface CarteDecouvrir {
  tmdb_id: number; media_type: TypeMedia; titre: string; annee: number | null; note: number | null
  nb_torrents: number; deja_possede: boolean | null; possede_type: 'film' | 'serie' | null
}
export interface FicheTitre {
  tmdb_id: number | null; media_type: TypeMedia; titre: string; annee: number | null; resume: string; genres: string[]
  note: number | null; deja_possede: boolean | null; possede_type: 'film' | 'serie' | null
}
export interface PropositionVeille {
  id: number; titre: string; date: string | null; info_url: string | null; indexeur: string | null; sources: number; taille: number
  envoyee: boolean; deja_possede: boolean | null; possede_type: 'film' | 'serie' | null
}
export interface Veille {
  id: number; titre: string; annee: number | null; media_type: string | null; statut: string; continue: boolean
  derniere_verification: string | null; derniere_trouvaille: string | null; propositions: PropositionVeille[]
}
export interface Destination { client_id: string; categorie?: string }
type Envoye = { envoye: boolean; client: string }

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
  // Nouveautés (lecture d'un cache de lycostorrent : pas de sortie Internet) et Découvrir
  modules: () => apiClientLong.get<{ modules: ModuleNouveautes[] }>('/medias/nouveautes/modules').then(r => r.data),
  nouveautes: (module: string) => apiClientLong.get<LectureNouveautes>(`/medias/nouveautes/${encodeURIComponent(module)}`).then(r => r.data),
  envoyerNouveaute: (corps: Destination & { module: string; guid: string }) =>
    apiClientLong.post<Envoye>('/medias/nouveautes/envoi', corps).then(r => r.data),
  grille: (categorie: 'movies' | 'tv') =>
    apiClientLong.get<{ items: CarteDecouvrir[]; en_cache: boolean; plex: PlexEtat }>(`/medias/decouvrir/${categorie}`).then(r => r.data),
  fiche: (type: TypeMedia, id: number) => apiClientLong.get<{ fiche: FicheTitre }>(`/medias/decouvrir/detail/${type}/${id}`).then(r => r.data),
  torrentsDecouvrir: (type: TypeMedia, id: number) =>
    apiClientLong.get<{ torrents: TorrentCatalogue[] }>(`/medias/decouvrir/torrents/${type}/${id}`).then(r => r.data),
  envoyerDecouvrir: (corps: Destination & { media_type: TypeMedia; tmdb_id: number; guid: string }) =>
    apiClientLong.post<Envoye>('/medias/decouvrir/envoi', corps).then(r => r.data),
  // Veille : vérifier et envoyer sortent sur Internet (confirmation à l'écran) ; la création se fait dans lycostorrent.
  veilles: () => apiClientLong.get<{ veilles: Veille[]; plex: PlexEtat }>('/medias/veille').then(r => r.data),
  verifierVeille: (id: number) => apiClientLong.post<{ occupe: boolean; trouve: boolean }>(`/medias/veille/${id}/verifier`).then(r => r.data),
  pauseVeille: (id: number) => apiClientLong.post<{ statut: string }>(`/medias/veille/${id}/pause`).then(r => r.data),
  reprendreVeille: (id: number) => apiClientLong.post<{ statut: string }>(`/medias/veille/${id}/reprise`).then(r => r.data),
  envoyerProposition: (id: number, corps: Destination) =>
    apiClientLong.post<Envoye>(`/medias/veille/propositions/${id}/envoi`, corps).then(r => r.data),
}
