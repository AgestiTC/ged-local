import plugin from 'tailwindcss/plugin'
import { NUANCES, reglesCss } from './src/themes/palettes.js'

/**
 * Couleur d'accent en variables CSS (étape 2 du plan thèmes des saisons).
 * `blue` (la vraie couleur d'accent de l'appli) et `primary` (alias, pour le code neuf) pointent sur
 * `--accent-<nuance>`, définies par thème dans src/themes/palettes.js. `<alpha-value>` garde les
 * opacités (`bg-blue-50/40`).
 */
const accent = Object.fromEntries(NUANCES.map((n) => [n, `rgb(var(--accent-${n}) / <alpha-value>)`]))

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',   // bascule clair/sombre pilotée par la classe `dark` sur <html>
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        blue: accent,
        primary: accent,
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [
    // :root = thème Neutre (bleu de Tailwind à l'identique), html[data-theme="<id>"] = les autres.
    plugin(({ addBase }) => addBase(reglesCss())),
  ],
}
