/**
 * Palettes des thèmes — source unique (étape 2 du plan docs/plan-navbar-themes-saisons.md)
 * ===========================================================================================
 * La couleur d'accent de Matothèque est la palette `blue` de Tailwind (≈1 000 emplois, 176 fichiers).
 * `tailwind.config.js` la remplace par des variables CSS (`--accent-50` … `--accent-950`) dont les
 * valeurs viennent d'ici : `:root` reçoit le thème Neutre (= le bleu de Tailwind, à l'identique :
 * aucun changement visible), et `html[data-theme="<id>"]` les autres.
 *
 * Une seule échelle sert le clair ET le sombre : les classes `dark:` prennent déjà des nuances plus
 * claires (400, 300). Les contrastes des deux modes sont vérifiés par `palettes.test.ts`.
 *
 * Thèmes chauds ou clairs (jaune, orange, rose…) : échelle Tailwind DÉCALÉE d'un cran (600 ← 700…),
 * sinon le texte blanc sur un bouton `bg-blue-600` serait illisible.
 *
 * Fichier en JS pur (pas TS) : il est importé par tailwind.config.js. Valeurs figées en hexadécimal
 * pour ne pas embarquer `tailwindcss/colors` dans l'écran.
 */

/** Nuances de l'échelle, dans l'ordre de Tailwind. */
export const NUANCES = ["50","100","200","300","400","500","600","700","800","900","950"]

/** @type {{ id: string, nom: string, couleurs: string, accent: Record<string, string> }[]} */
export const THEMES = [
  {
    id: "neutre", nom: "Neutre", couleurs: "bleu actuel",
    // blue
    accent: { '50': '#eff6ff', '100': '#dbeafe', '200': '#bfdbfe', '300': '#93c5fd', '400': '#60a5fa', '500': '#3b82f6', '600': '#2563eb', '700': '#1d4ed8', '800': '#1e40af', '900': '#1e3a8a', '950': '#172554' },
  },
  {
    id: "nouvel-an", nom: "Jour de l'an", couleurs: "nuit et or",
    // indigo
    accent: { '50': '#eef2ff', '100': '#e0e7ff', '200': '#c7d2fe', '300': '#a5b4fc', '400': '#818cf8', '500': '#6366f1', '600': '#4f46e5', '700': '#4338ca', '800': '#3730a3', '900': '#312e81', '950': '#1e1b4b' },
  },
  {
    id: "epiphanie", nom: "Épiphanie", couleurs: "or et crème",
    // yellow décalé d'un cran, et de deux à partir de 500 : le jaune-600 sous du texte blanc tombe à 2,9
    accent: { '50': '#fefce8', '100': '#fef9c3', '200': '#fef08a', '300': '#fde047', '400': '#eab308', '500': '#a16207', '600': '#854d0e', '700': '#713f12', '800': '#422006', '900': '#422006', '950': '#422006' },
  },
  {
    id: "chandeleur", nom: "Chandeleur", couleurs: "beurre et caramel",
    // amber décalé d'un cran
    accent: { '50': '#fffbeb', '100': '#fef3c7', '200': '#fde68a', '300': '#fcd34d', '400': '#f59e0b', '500': '#d97706', '600': '#b45309', '700': '#92400e', '800': '#78350f', '900': '#451a03', '950': '#451a03' },
  },
  {
    id: "mardi-gras", nom: "Mardi gras", couleurs: "violet, vert, or",
    // purple
    accent: { '50': '#faf5ff', '100': '#f3e8ff', '200': '#e9d5ff', '300': '#d8b4fe', '400': '#c084fc', '500': '#a855f7', '600': '#9333ea', '700': '#7e22ce', '800': '#6b21a8', '900': '#581c87', '950': '#3b0764' },
  },
  {
    id: "paques", nom: "Pâques", couleurs: "pastels",
    // pink décalé d'un cran
    accent: { '50': '#fdf2f8', '100': '#fce7f3', '200': '#fbcfe8', '300': '#f9a8d4', '400': '#ec4899', '500': '#db2777', '600': '#be185d', '700': '#9d174d', '800': '#831843', '900': '#500724', '950': '#500724' },
  },
  {
    id: "ete", nom: "Été", couleurs: "turquoise et soleil",
    // cyan décalé d'un cran
    accent: { '50': '#ecfeff', '100': '#cffafe', '200': '#a5f3fc', '300': '#67e8f9', '400': '#06b6d4', '500': '#0891b2', '600': '#0e7490', '700': '#155e75', '800': '#164e63', '900': '#083344', '950': '#083344' },
  },
  {
    id: "rentree", nom: "Rentrée", couleurs: "bleu cartable et rouge",
    // sky décalé d'un cran
    accent: { '50': '#f0f9ff', '100': '#e0f2fe', '200': '#bae6fd', '300': '#7dd3fc', '400': '#0ea5e9', '500': '#0284c7', '600': '#0369a1', '700': '#075985', '800': '#0c4a6e', '900': '#082f49', '950': '#082f49' },
  },
  {
    id: "halloween", nom: "Halloween", couleurs: "orange et nuit",
    // orange décalé d'un cran
    accent: { '50': '#fff7ed', '100': '#ffedd5', '200': '#fed7aa', '300': '#fdba74', '400': '#f97316', '500': '#ea580c', '600': '#c2410c', '700': '#9a3412', '800': '#7c2d12', '900': '#431407', '950': '#431407' },
  },
  {
    id: "noel", nom: "Noël", couleurs: "vert sapin et rouge",
    // green décalé d'un cran
    accent: { '50': '#f0fdf4', '100': '#dcfce7', '200': '#bbf7d0', '300': '#86efac', '400': '#22c55e', '500': '#16a34a', '600': '#15803d', '700': '#166534', '800': '#14532d', '900': '#052e16', '950': '#052e16' },
  },
]

export const THEME_PAR_DEFAUT = 'neutre'

/** "#2563eb" → "37 99 235" (forme attendue par rgb(var(--x) / <alpha-value>)). */
export function canaux(hex) {
  const n = parseInt(hex.slice(1), 16)
  return `${(n >> 16) & 255} ${(n >> 8) & 255} ${n & 255}`
}

/** Variables CSS d'un thème : { "--accent-50": "239 246 255", … }. */
export function variablesDuTheme(theme) {
  return Object.fromEntries(NUANCES.map((s) => [`--accent-${s}`, canaux(theme.accent[s])]))
}

/** Règles de base injectées par le plugin Tailwind : :root = Neutre, puis un sélecteur par thème. */
export function reglesCss() {
  const regles = {}
  for (const t of THEMES) {
    const sel = t.id === THEME_PAR_DEFAUT ? ':root' : `html[data-theme="${t.id}"]`
    regles[sel] = variablesDuTheme(t)
  }
  return regles
}
