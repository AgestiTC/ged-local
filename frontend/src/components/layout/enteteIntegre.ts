/**
 * Contexte de l'en-tête « intégré » à la barre colorée (thèmes des saisons) : les boutons-icônes
 * s'y teintent en carrés translucides clairs au lieu du gris de la boîte blanche.
 * Les classes sont en `md:` : sous `md` (téléphone) l'en-tête reste blanc, donc inchangé.
 * Les menus déroulants gardent leur fond blanc : ils n'utilisent JAMAIS ces classes.
 */
import { createContext, useContext } from 'react'

export interface EnteteContexte { integre: boolean; theme?: string }
export const EnteteIntegreContext = createContext<EnteteContexte>({ integre: false })
export const useEntete = (): EnteteContexte => useContext(EnteteIntegreContext)

/** Bouton compact, carré translucide, texte clair (anneau de focus blanc). */
export const BOUTON_INTEGRE = 'bouton-integre md:bg-white/15 md:hover:bg-white/25 md:text-white md:hover:text-white '
  + 'md:h-7 md:min-w-[1.75rem] md:px-1.5 md:py-0 md:inline-flex md:items-center md:justify-center md:text-[11px] '
  + 'md:focus:outline-none md:focus-visible:ring-2 md:focus-visible:ring-white'

/** Renvoie les classes de bouton intégré si l'en-tête est intégré, sinon rien. */
export const boutonIntegre = (integre: boolean): string => (integre ? BOUTON_INTEGRE : '')
