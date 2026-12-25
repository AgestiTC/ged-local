/**
 * Store Assistant Rapport — Zustand
 * =================================
 * État levé de l'Assistant « Trouver des documents » : le besoin saisi (ou la liste de pièces
 * collée) et les pièces proposées. Partagé entre l'INPUT (étape ② de la page Rapports) et
 * l'AFFICHAGE des propositions dans le panneau « Résultat ».
 *
 * Deux entrées : « besoin » (l'IA déduit les pièces, puis recherche) et « liste » (les pièces sont
 * données une par ligne, aucune IA : recherche directe).
 */
import { create } from 'zustand'
import { assistantApi, type PieceProposee } from '../api'
import { refusEnvoiIa, RefusEnvoiIa } from '../utils/gardeEnvoiIa'
import { lignesPieces } from '../utils/pieces'

export type ModeAssistant = 'besoin' | 'liste'

interface ReportAssistantState {
  mode: ModeAssistant
  besoin: string
  liste: string
  loading: boolean
  pieces: PieceProposee[] | null
  /** Ce qui a produit les propositions affichées : le besoin, ou « liste de N pièces ». */
  legende: string

  setMode: (m: ModeAssistant) => void
  setBesoin: (v: string) => void
  setListe: (v: string) => void
  /** Lance la déduction des pièces par l'IA. Retourne le nombre total de fichiers proposés (ou null si besoin trop court). */
  proposer: () => Promise<number | null>
  /** Cherche chaque pièce de la liste collée, sans IA. Retourne le total de fichiers proposés (ou null si liste vide). */
  proposerListe: () => Promise<number | null>
  clear: () => void
}

const total = (pieces: PieceProposee[]) => pieces.reduce((n, p) => n + p.documents.length, 0)

export const useReportAssistantStore = create<ReportAssistantState>((set, get) => ({
  mode: 'besoin',
  besoin: '',
  liste: '',
  loading: false,
  pieces: null,
  legende: '',

  setMode: (mode) => set({ mode }),
  setBesoin: (besoin) => set({ besoin }),
  setListe: (liste) => set({ liste }),

  proposer: async () => {
    const besoin = get().besoin.trim()
    if (besoin.length < 3) return null
    // Destination de l'IA relue juste avant l'envoi : refus → on lève (l'écran affiche le message).
    const refus = await refusEnvoiIa()
    if (refus) throw new RefusEnvoiIa(refus)
    set({ loading: true, pieces: null })
    try {
      const r = await assistantApi.pieces(besoin)
      set({ pieces: r.pieces, legende: besoin, loading: false })
      return total(r.pieces)
    } catch (e) {
      set({ loading: false })
      throw e
    }
  },

  proposerListe: async () => {
    const pieces = lignesPieces(get().liste)
    if (!pieces.length) return null
    // Aucune IA ici : pas de garde d'envoi, la liste ne quitte pas la GED.
    set({ loading: true, pieces: null })
    try {
      const r = await assistantApi.liste(pieces)
      set({ pieces: r.pieces, legende: r.besoin, loading: false })
      return total(r.pieces)
    } catch (e) {
      set({ loading: false })
      throw e
    }
  },

  clear: () => set({ pieces: null }),
}))
