/**
 * Store Apparence — disposition du menu (plan thèmes des saisons, décision T1)
 * ============================================================================
 * « haut » (défaut, T1) : barre de navigation en haut, un menu déroulant par groupe, comme Dolibarr.
 * « lateral » : le menu latéral d'avant. Sur téléphone, le tiroir reste dans les deux cas.
 * Gardé sur l'appareil ; l'étape 6 le range en base, par utilisateur (T5).
 */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export type Disposition = 'haut' | 'lateral'

interface ApparenceState {
  disposition: Disposition
  setDisposition: (d: Disposition) => void
}

export const useApparenceStore = create<ApparenceState>()(persist(
  (set) => ({
    disposition: 'haut',
    setDisposition: (disposition) => set({ disposition }),
  }),
  { name: 'matotheque-apparence' },
))
