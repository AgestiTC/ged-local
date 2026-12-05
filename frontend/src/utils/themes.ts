/**
 * Les 7 thèmes de l'application — constante PARTAGÉE
 * ==================================================
 * Un seul endroit dit « quels thèmes, dans quel ordre, avec quel nom et quelle icône » : le tableau de
 * bord de Paramètres (utils/themesParametres.ts) et le menu principal (components/layout) le lisent
 * tous deux, pour qu'un même mot désigne la même chose des deux côtés.
 */
import { Bot, FolderOpen, Home, Mail, Plug, Server, ShieldCheck, type LucideIcon } from 'lucide-react'

export type ThemeId =
  | 'documents' | 'ia' | 'communication' | 'personnel' | 'integrations' | 'securite' | 'systeme'

export interface ThemeDef { id: ThemeId; libelle: string; Icon: LucideIcon }

// L'ordre de ce tableau est l'ordre d'affichage des thèmes.
export const THEMES: readonly ThemeDef[] = [
  { id: 'documents',     libelle: 'Documents',                 Icon: FolderOpen },
  { id: 'ia',            libelle: 'Intelligence artificielle', Icon: Bot },
  { id: 'communication', libelle: 'Communication',             Icon: Mail },
  { id: 'personnel',     libelle: 'Personnel & foyer',         Icon: Home },
  { id: 'integrations',  libelle: 'Intégrations',              Icon: Plug },
  { id: 'securite',      libelle: 'Sécurité & accès',          Icon: ShieldCheck },
  { id: 'systeme',       libelle: 'Système',                   Icon: Server },
]

export function themeParId(id: ThemeId): ThemeDef {
  return THEMES.find(t => t.id === id)!
}
