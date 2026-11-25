/**
 * Thèmes du tableau de bord de Paramètres
 * =======================================
 * Les cartes de Paramètres étaient alignées à plat, dans l'ordre historique d'ajout (24 au
 * 25/11/2026) : « Boîtes mail » à côté d'« Antivirus », « Prompts système » loin de « Services
 * & modèles IA ». Elles sont désormais rangées par THÈME (docs/plan-parametres-regroupement.md).
 *
 * RÈGLE pour toute nouvelle section : lui donner un `groupe` de cette liste (le champ est
 * obligatoire dans SETTINGS_SECTIONS, le build échoue sinon). Si aucun thème ne convient,
 * en proposer un nouveau ici plutôt que de forcer un classement bancal.
 */

export type ThemeParametres =
  | 'documents' | 'ia' | 'communication' | 'personnel' | 'integrations' | 'securite' | 'systeme'

export interface ThemeInfo { id: ThemeParametres | 'autres'; libelle: string }

// L'ordre de ce tableau est l'ordre d'affichage des thèmes.
export const THEMES_PARAMETRES: readonly ThemeInfo[] = [
  { id: 'documents',     libelle: 'Documents' },
  { id: 'ia',            libelle: 'Intelligence artificielle' },
  { id: 'communication', libelle: 'Communication' },
  { id: 'personnel',     libelle: 'Personnel & foyer' },
  { id: 'integrations',  libelle: 'Intégrations' },
  { id: 'securite',      libelle: 'Sécurité & accès' },
  { id: 'systeme',       libelle: 'Système' },
]

// Filet de sécurité : une section au thème inconnu reste visible, en dernier, plutôt que
// de disparaître du tableau de bord.
const AUTRES: ThemeInfo = { id: 'autres', libelle: 'Autres' }

export interface GroupeSections<S> { theme: ThemeInfo; sections: S[] }

/** Libellé du thème d'une section (fil d'ariane). */
export function libelleTheme(groupe: string): string {
  return (THEMES_PARAMETRES.find(t => t.id === groupe) ?? AUTRES).libelle
}

/**
 * Range les sections par thème : ordre des thèmes = THEMES_PARAMETRES, ordre des sections
 * conservé dans chaque thème, thèmes sans section retirés (utile pendant une recherche).
 */
export function grouperSections<S extends { groupe: ThemeParametres }>(sections: readonly S[]): GroupeSections<S>[] {
  const parTheme = new Map<string, S[]>()
  for (const s of sections) {
    const cle = THEMES_PARAMETRES.some(t => t.id === s.groupe) ? s.groupe : AUTRES.id
    const liste = parTheme.get(cle)
    if (liste) liste.push(s)
    else parTheme.set(cle, [s])
  }
  return [...THEMES_PARAMETRES, AUTRES]
    .filter(t => parTheme.has(t.id))
    .map(t => ({ theme: t, sections: parTheme.get(t.id)! }))
}
