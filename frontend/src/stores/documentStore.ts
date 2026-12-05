/**
 * Store Documents — Zustand
 * ==========================
 * Gère la liste des documents et la sélection multi-fichiers
 * (le suivi des uploads/jobs a été retiré le 05/12/2026 : plus aucun appelant).
 */

import { create } from 'zustand'
import type { Document } from '../types'
import { documentsApi, extractApi } from '../api'

interface DocumentState {
  documents: Document[]
  total: number
  page: number
  loading: boolean
  error: string | null
  /** Sélection de la page Créer (rapport). Fusion avec gedSelectionStore écartée : voir plan étape 9. */
  selectedIds: Set<string>
  /**
   * Métadonnées des documents cochés depuis l'ARBRE (page Créer), qui ne passent jamais par
   * `fetchDocuments` et sont donc absents de `documents`. Sans ce registre, tout calcul basé
   * sur la sélection (estimation du contexte…) voyait « 0 document » alors que plusieurs
   * étaient cochés. Alimenté à la sélection, jamais purgé (quelques octets par entrée).
   */
  metaSelection: Record<string, { nom: string; taille_octets?: number; texte_longueur?: number }>

  /** Mémorise les métadonnées de documents connus hors `documents` (picker en arbre). */
  memoriserMeta: (docs: Array<{ id: string; nom: string; taille_octets?: number; texte_longueur?: number }>) => void
  fetchDocuments: (params?: { page?: number; page_size?: number; q?: string; statut?: string; extension?: string; texte?: boolean }) => Promise<void>
  selectDocument: (id: string) => void
  deselectDocument: (id: string) => void
  selectMany: (ids: string[]) => void
  deselectMany: (ids: string[]) => void
  deselectAll: () => void
  toggleSelect: (id: string) => void
  isSelected: (id: string) => boolean
  relaunchExtraction: (id: string) => Promise<void>
}

export const useDocumentStore = create<DocumentState>((set, get) => ({
  documents: [],
  total: 0,
  page: 1,
  loading: false,
  error: null,
  selectedIds: new Set(),
  metaSelection: {},

  memoriserMeta: (docs) => set(s => {
    const next = { ...s.metaSelection }
    for (const d of docs) next[d.id] = { nom: d.nom, taille_octets: d.taille_octets, texte_longueur: d.texte_longueur }
    return { metaSelection: next }
  }),

  fetchDocuments: async (params) => {
    set({ loading: true, error: null })
    try {
      const data = await documentsApi.list({ page: get().page, page_size: 50, ...params })
      set({ documents: data.documents, total: data.total, page: data.page, loading: false })
    } catch (e: unknown) {
      set({ error: e instanceof Error ? e.message : 'Erreur chargement', loading: false })
    }
  },

  selectDocument: (id) => set(s => ({ selectedIds: new Set([...s.selectedIds, id]) })),

  selectMany: (ids) => set(s => ({ selectedIds: new Set([...s.selectedIds, ...ids]) })),

  deselectMany: (ids) => set(s => {
    const next = new Set(s.selectedIds)
    ids.forEach(id => next.delete(id))
    return { selectedIds: next }
  }),

  deselectDocument: (id) =>
    set(s => {
      const next = new Set(s.selectedIds)
      next.delete(id)
      return { selectedIds: next }
    }),

  toggleSelect: (id) => {
    if (get().selectedIds.has(id)) get().deselectDocument(id)
    else get().selectDocument(id)
  },

  deselectAll: () => set({ selectedIds: new Set() }),
  isSelected: (id) => get().selectedIds.has(id),

  // Relance sans suivi : l'avancement se lit dans « Tâches ».
  relaunchExtraction: async (id) => { await extractApi.relancer(id) },
}))
