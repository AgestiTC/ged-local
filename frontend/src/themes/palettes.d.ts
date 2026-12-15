/** Types de palettes.js (fichier en JS pur parce qu'importé par tailwind.config.js). */
export type Nuance = '50' | '100' | '200' | '300' | '400' | '500' | '600' | '700' | '800' | '900' | '950'

export interface ThemePalette {
  id: string
  nom: string
  couleurs: string
  accent: Record<Nuance, string>
}

export const NUANCES: Nuance[]
export const THEMES: ThemePalette[]
export const THEME_PAR_DEFAUT: string
export function canaux(hex: string): string
export function variablesDuTheme(theme: ThemePalette): Record<string, string>
export function reglesCss(): Record<string, Record<string, string>>
