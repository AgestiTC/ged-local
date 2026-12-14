/** Lecture à voix haute : le choix de la personne, lu UNE fois pour tous les boutons, et le texte en cours de lecture. */
import { create } from 'zustand'
import { lectureVoixApi, type EtatLecture } from '../api/lectureVoix'

let demande: Promise<void> | null = null
let fin: ReturnType<typeof setTimeout> | undefined

interface Store {
  etat: EtatLecture | null
  /** Bouton dont le texte est lu (durée ESTIMÉE : Home Assistant ne signale pas la fin). */
  enLecture: string | null
  charger: () => void
  poser: (etat: EtatLecture) => void
  debuter: (id: string, secondes: number) => void
  finir: () => void
}

export const useLectureVoixStore = create<Store>(set => ({
  etat: null,
  enLecture: null,
  // Un refus (compte enfant, authentification éteinte) laisse `etat` à null : le bouton reste caché.
  charger: () => { demande ??= lectureVoixApi.etat().then(etat => set({ etat })).catch(() => undefined) },
  poser: etat => set({ etat }),
  debuter: (id, secondes) => {
    clearTimeout(fin)
    set({ enLecture: id })
    fin = setTimeout(() => set({ enLecture: null }), secondes * 1000)
  },
  finir: () => { clearTimeout(fin); set({ enLecture: null }) },
}))
