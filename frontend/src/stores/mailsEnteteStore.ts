/**
 * Store ✉ de l'en-tête — Zustand (plan mails/agenda, D9)
 * =====================================================
 * Les compteurs du ✉ (boîtes, non-lus, prioritaires non traités) arrivent AVEC la cloche
 * (`/notifications`, relue chaque minute) : pas d'interrogation de plus pour l'en-tête.
 * La cloche les pose ici et y branche sa relecture ; « Mes mails » la demande après chaque
 * changement (mail traité, lu…), pour que le compteur baisse sans recharger la page.
 */
import { create } from 'zustand'

export interface CompteursMailsEntete {
  boites: number
  non_lus: number
  prioritaires: number
}

interface MailsEnteteState {
  /** Null : pas encore lus, ou personne de connecté (une boîte mail est personnelle). */
  compteurs: CompteursMailsEntete | null
  poser: (c: CompteursMailsEntete | null) => void
  /** Relit la cloche (et donc ces compteurs) ; sans effet tant que la cloche n'est pas montée. */
  relire: () => void
  brancher: (relire: () => void) => void
}

export const useMailsEnteteStore = create<MailsEnteteState>((set) => ({
  compteurs: null,
  poser: (compteurs) => set({ compteurs }),
  relire: () => {},
  brancher: (relire) => set({ relire }),
}))
