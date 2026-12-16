/**
 * Store Apparence — disposition du menu et thème des saisons (plan docs/plan-navbar-themes-saisons.md)
 * =====================================================================================================
 * - disposition : « haut » (défaut, T1) = barre de navigation en haut ; « lateral » = menu latéral d'avant.
 *   Sur téléphone, le tiroir reste dans les deux cas.
 * - mode : « calendrier » (défaut) = « Laisser Matothèque suivre le calendrier » (T3/T4) ; « fixe » = le
 *   thème choisi (`themeFixe`).
 * - plages : plages des fêtes modifiées par l'utilisateur (fusionnées sur les défauts, cf. calendrier.ts).
 * - frise : décor sous la barre (T2, allumé par défaut) ; animations : neige / confettis (T2, ÉTEINT par
 *   défaut, et jamais si le système demande de réduire les animations).
 *
 * Rangé en base par personne (T5, /api/apparence) : `chargerServeur()` au démarrage, `changer()` enregistre.
 * La copie sur l'appareil sert seulement à afficher le bon thème avant la réponse du serveur.
 * Le thème appliqué est recopié dans `matotheque-theme-du-jour`, que le script de index.html pose AVANT
 * le premier rendu (pas de flash de couleur au chargement).
 */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { THEMES, THEME_PAR_DEFAUT } from '../themes/palettes.js'
import { plagesEffectives, themeDuCalendrier } from '../themes/calendrier'
import { apparenceApi, type PreferencesServeur } from '../api/apparence'

export type Disposition = 'haut' | 'lateral'
export type ModeTheme = 'calendrier' | 'fixe'

/** Clé lue par le script anti-flash de index.html : à garder synchrone avec lui. */
export const CLE_THEME_DU_JOUR = 'matotheque-theme-du-jour'

export interface PreferencesApparence {
  disposition: Disposition
  mode: ModeTheme
  themeFixe: string
  plages: Record<string, unknown>
  frise: boolean
  animations: boolean
  /** Scènes animées qui traversent la barre (T2 bis, allumé par défaut, jamais si réduction des animations). */
  scenes: boolean
}

export const PREFERENCES_PAR_DEFAUT: PreferencesApparence = {
  disposition: 'haut', mode: 'calendrier', themeFixe: THEME_PAR_DEFAUT, plages: {}, frise: true, animations: false, scenes: true,
}

interface ApparenceState extends PreferencesApparence {
  /** Choix de l'IA pour aujourd'hui (étape 7), lu sur le serveur ; null = le calendrier décide. */
  choixIa: { jour: string; theme: string; raison?: string; par?: 'ia' | 'calendrier' } | null
  /** La personne n'a rien choisi : le défaut de la maison s'applique. */
  suitDefaut: boolean
  defautMaison: PreferencesApparence
  peutAdmin: boolean
  setDisposition: (d: Disposition) => void
  modifier: (p: Partial<PreferencesApparence>) => void
  setChoixIa: (c: { jour: string; theme: string; raison?: string; par?: 'ia' | 'calendrier' } | null) => void
  /** Modifie ET enregistre sur le serveur (une erreur réseau laisse le choix sur l'appareil). */
  changer: (p: Partial<PreferencesApparence>) => Promise<void>
  chargerServeur: () => Promise<void>
  revenirAuDefaut: () => Promise<void>
  fixerDefautMaison: (p: PreferencesApparence) => Promise<void>
}

export function depuisServeur(p: PreferencesServeur): PreferencesApparence {
  return {
    disposition: p.disposition, mode: p.mode, themeFixe: p.theme_fixe, plages: p.plages ?? {},
    frise: p.frise, animations: p.animations, scenes: p.scenes ?? true,
  }
}

export function versServeur(p: PreferencesApparence): PreferencesServeur {
  return {
    disposition: p.disposition, mode: p.mode, theme_fixe: p.themeFixe, plages: p.plages,
    frise: p.frise, animations: p.animations, scenes: p.scenes,
  }
}

const preferencesDe = (s: PreferencesApparence): PreferencesApparence => ({
  disposition: s.disposition, mode: s.mode, themeFixe: s.themeFixe, plages: s.plages, frise: s.frise,
  animations: s.animations, scenes: s.scenes,
})

export const themeExiste = (id: string): boolean => THEMES.some(t => t.id === id)

/** « 2026-12-15 » pour un jour LOCAL. */
export function jourIso(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/**
 * Thème à afficher ce jour-là :
 *  - mode fixe → le thème choisi (s'il existe) ;
 *  - calendrier → le choix de l'IA s'il porte sur CE jour et désigne un thème de la liste (T4 : jamais un
 *    thème inventé), sinon le calendrier exact.
 * Une plage modifiée par l'utilisateur prime sur l'IA : l'IA ne connaît que les plages par défaut.
 */
export function themeAffiche(p: PreferencesApparence, choixIa: ApparenceState['choixIa'], jour = new Date()): string {
  if (p.mode === 'fixe') return themeExiste(p.themeFixe) ? p.themeFixe : THEME_PAR_DEFAUT
  const plagesPerso = Object.keys(p.plages ?? {}).length > 0
  if (!plagesPerso && choixIa && choixIa.jour === jourIso(jour) && themeExiste(choixIa.theme)) return choixIa.theme
  return themeDuCalendrier(jour, plagesEffectives(p.plages))
}

/** Pose le thème sur <html> et le recopie pour le script anti-flash. */
export function appliquerTheme(id: string): void {
  const racine = document.documentElement
  if (id === THEME_PAR_DEFAUT) delete racine.dataset.theme
  else racine.dataset.theme = id
  try { localStorage.setItem(CLE_THEME_DU_JOUR, id) } catch { /* navigation privée : le thème vaut pour la visite */ }
}

export const useApparenceStore = create<ApparenceState>()(persist(
  (set, get) => ({
    ...PREFERENCES_PAR_DEFAUT,
    choixIa: null,
    suitDefaut: true,
    defautMaison: PREFERENCES_PAR_DEFAUT,
    peutAdmin: false,
    setDisposition: (disposition) => { void get().changer({ disposition }) },
    modifier: (p) => set(p),
    setChoixIa: (choixIa) => set({ choixIa }),
    changer: async (p) => {
      set({ ...p, suitDefaut: false })
      try { await apparenceApi.enregistrer(versServeur(preferencesDe(get()))) } catch { /* gardé sur l'appareil */ }
    },
    chargerServeur: async () => {
      try {
        const e = await apparenceApi.lire()
        const defautMaison = depuisServeur(e.defaut)
        set({
          ...(e.preferences ? depuisServeur(e.preferences) : defautMaison),
          suitDefaut: !e.preferences, defautMaison, peutAdmin: e.peut_admin, choixIa: e.choix_ia,
        })
      } catch { /* hors ligne, ou personne non connectée : la copie de l'appareil reste */ }
    },
    revenirAuDefaut: async () => {
      try { await apparenceApi.revenirAuDefaut() } catch { return }
      set({ ...get().defautMaison, suitDefaut: true })
    },
    fixerDefautMaison: async (p) => {
      await apparenceApi.fixerDefaut(versServeur(p))
      set({ defautMaison: p, ...(get().suitDefaut ? p : {}) })
    },
  }),
  {
    name: 'matotheque-apparence',
    // Le choix de l'IA n'est pas une préférence : il est relu sur le serveur.
    partialize: ({ disposition, mode, themeFixe, plages, frise, animations, scenes, suitDefaut }) =>
      ({ disposition, mode, themeFixe, plages, frise, animations, scenes, suitDefaut }),
  },
))
