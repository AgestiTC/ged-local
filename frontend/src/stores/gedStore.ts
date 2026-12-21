/**
 * Store GED — Zustand
 * ====================
 * Gère l'état de la recherche et des résultats de la GED.
 */

import { create } from 'zustand'
import type { SearchFilters, SearchType } from '../types'
import { searchApi, type EpisodeTrouve, type RessourceTrouvee, type SearchResponse } from '../api'
import { paramsInfos } from '../utils/filtresInfos'

const PAGE_SIZE = 20

// Garde anti-race : seule la dernière recherche lancée peut écrire les résultats.
// Une réponse obsolète (requête plus ancienne) est ignorée.
let _searchSeq = 0

interface GEDState {
  query: string
  searchType: SearchType
  filters: SearchFilters
  results: SearchResponse['resultats']
  // Ressources des Dossiers trouvées à côté des documents (page 1 seulement).
  ressources: RessourceTrouvee[]
  episodes: EpisodeTrouve[]
  total: number
  // Pertinence ABSOLUE : nbPertinents = 0 → « Aucun document pertinent » (les `results`
  // restent renvoyés, marqués, pour « Afficher quand même » sans second appel réseau).
  nbPertinents: number
  nbMasques: number
  // La recherche par le sens n'a pas pu avoir lieu (Ollama occupé ou arrêté) : les résultats
  // ne viennent que du texte. Sans ce drapeau, « 0 résultat » se lisait « ça n'existe pas ».
  semantiqueIndisponible: boolean
  repliTexte: boolean
  hasMore: boolean
  currentOffset: number
  loading: boolean
  loadingMore: boolean
  error: string | null
  tags: Array<{ tag: string; nb_documents: number }>
  categories: Array<{ categorie: string; nb_documents: number }>

  setQuery: (q: string) => void
  setSearchType: (type: SearchType) => void
  setFilters: (filters: SearchFilters) => void
  search: () => Promise<void>
  loadMore: () => Promise<void>
  clearResults: () => void
  loadTags: () => Promise<void>
  loadCategories: () => Promise<void>
}

export const useGEDStore = create<GEDState>((set, get) => ({
  query: '',
  searchType: 'hybrid',
  filters: {},
  results: [],
  ressources: [],
  episodes: [],
  total: 0,
  nbPertinents: 0,
  nbMasques: 0,
  semantiqueIndisponible: false,
  repliTexte: false,
  hasMore: false,
  currentOffset: 0,
  loading: false,
  loadingMore: false,
  error: null,
  tags: [],
  categories: [],

  setQuery: (query) => set({ query }),
  setSearchType: (searchType) => set({ searchType }),
  setFilters: (filters) => set({ filters }),

  search: async () => {
    const { query, searchType, filters } = get()
    if (!query.trim()) return

    const seq = ++_searchSeq   // marque cette recherche comme la plus récente
    // Encadrés Dossiers / épisodes vidés d'emblée : après une erreur, ceux de la recherche
    // précédente ne doivent pas réapparaître sous la nouvelle requête.
    set({ loading: true, error: null, currentOffset: 0, ressources: [], episodes: [] })
    try {
      const data = await searchApi.search({
        q: query,
        type: searchType,
        limit: PAGE_SIZE,
        offset: 0,
        categorie: filters.categorie,
        extension: filters.extension,
        ...paramsInfos(filters),
      })
      if (seq !== _searchSeq) return   // une recherche plus récente a démarré → on ignore
      set({
        results: data.resultats,
        ressources: data.ressources ?? [],
        episodes: data.episodes ?? [],
        total: data.total,
        nbPertinents: data.nb_pertinents ?? data.resultats.length,
        nbMasques: data.nb_masques ?? 0,
        semantiqueIndisponible: data.moteur_semantique === 'indisponible',
        repliTexte: Boolean(data.repli_texte),
        hasMore: data.has_more,
        currentOffset: PAGE_SIZE,
        loading: false,
      })
    } catch (e: unknown) {
      if (seq !== _searchSeq) return
      set({ error: e instanceof Error ? e.message : 'Erreur recherche', loading: false })
    }
  },

  loadMore: async () => {
    const { query, searchType, filters, currentOffset, loadingMore, hasMore, results } = get()
    if (!query.trim() || loadingMore || !hasMore) return

    const seq = _searchSeq   // rattaché à la recherche courante
    set({ loadingMore: true })
    try {
      const data = await searchApi.search({
        q: query,
        type: searchType,
        limit: PAGE_SIZE,
        offset: currentOffset,
        categorie: filters.categorie,
        extension: filters.extension,
        ...paramsInfos(filters),
      })
      if (seq !== _searchSeq) return   // une nouvelle recherche a eu lieu → on n'ajoute pas
      set({
        results: [...results, ...data.resultats],
        total: data.total,
        // Compteurs globaux à la recherche (pas à la page) → stables d'une page à l'autre.
        nbPertinents: data.nb_pertinents ?? get().nbPertinents,
        nbMasques: data.nb_masques ?? get().nbMasques,
        hasMore: data.has_more,
        currentOffset: currentOffset + PAGE_SIZE,
        loadingMore: false,
      })
    } catch {
      if (seq === _searchSeq) set({ loadingMore: false })
    }
  },

  clearResults: () =>
    set({ results: [], ressources: [], episodes: [], total: 0, nbPertinents: 0, nbMasques: 0, semantiqueIndisponible: false,
          repliTexte: false, query: '', hasMore: false, currentOffset: 0 }),

  loadTags: async () => {
    try {
      const data = await searchApi.getTags()
      set({ tags: data.tags })
    } catch { /* silencieux */ }
  },

  loadCategories: async () => {
    try {
      const data = await searchApi.getCategories()
      set({ categories: data.categories })
    } catch { /* silencieux */ }
  },
}))
