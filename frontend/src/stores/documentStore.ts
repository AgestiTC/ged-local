/**
 * Store Documents — Zustand
 * ==========================
 * Gère la sélection multi-fichiers de la page Créer (rapport) et le registre de métadonnées associé.
 * Retirés : le suivi des uploads/jobs (05/12/2026) puis la liste `documents` et `fetchDocuments`
 * (plus aucun appelant : les écrans chargent leurs listes eux-mêmes).
 */

import { create } from 'zustand'
import { extractApi } from '../api'

interface DocumentState {
  /** Sélection de la page Créer (rapport). Fusion avec gedSelectionStore écartée : voir plan étape 9. */
  selectedIds: Set<string>
  /**
   * Métadonnées des documents vus dans l'ARBRE (page Créer), cochés ou non : chaque niveau chargé enregistre
   * tous ses fichiers, et cocher un dossier entier ou un résultat de recherche enregistre ceux-là. Sans ce
   * registre, tout calcul basé sur la sélection (estimation du contexte…) voyait « 0 document ». Indexé par
   * IDENTIFIANT, donc indépendant du niveau affiché ; une longueur de texte `null` = inconnue. Jamais purgé (quelques octets par entrée).
   */
  metaSelection: Record<string, { nom: string; taille_octets?: number | null; texte_longueur?: number | null }>

  /** Mémorise les métadonnées des documents cochés (picker en arbre). */
  memoriserMeta: (docs: Array<{ id: string; nom: string; taille_octets?: number | null; texte_longueur?: number | null }>) => void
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
  selectedIds: new Set(),
  metaSelection: {},

  memoriserMeta: (docs) => set(s => {
    const next = { ...s.metaSelection }
    for (const d of docs) {
      // Une entrée plus pauvre (liste sans longueur de texte) n'efface pas ce qu'on savait déjà du document.
      const avant = next[d.id]
      next[d.id] = {
        nom: d.nom,
        taille_octets: d.taille_octets ?? avant?.taille_octets,
        texte_longueur: d.texte_longueur ?? avant?.texte_longueur,
      }
    }
    return { metaSelection: next }
  }),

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
