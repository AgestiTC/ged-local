/**
 * Palettes des thèmes : lisibilité d'abord (plan thèmes des saisons, « Points de vigilance »).
 * Une palette qui ne passe pas ces contrastes n'est pas livrée.
 */
import { describe, it, expect } from 'vitest'
import { THEMES, NUANCES, THEME_PAR_DEFAUT, canaux, reglesCss, variablesDuTheme } from './palettes.js'

/** Luminance relative WCAG 2.x d'une couleur « #rrggbb ». */
function luminance(hex: string): number {
  const [r, g, b] = canaux(hex).split(' ').map((v) => {
    const c = Number(v) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contraste(a: string, b: string): number {
  const [l1, l2] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (l1 + 0.05) / (l2 + 0.05)
}

const BLANC = '#ffffff'
const GRIS_900 = '#111827' // fond sombre de l'appli (dark:bg-gray-900)
const GRIS_800 = '#1f2937' // cartes en sombre (dark:bg-gray-800)

describe('palettes des thèmes', () => {
  it('le thème Neutre reprend le bleu de Tailwind à l’identique (aucun changement visible)', () => {
    const neutre = THEMES.find((t) => t.id === THEME_PAR_DEFAUT)!
    expect(neutre.accent).toEqual({
      50: '#eff6ff', 100: '#dbeafe', 200: '#bfdbfe', 300: '#93c5fd', 400: '#60a5fa', 500: '#3b82f6',
      600: '#2563eb', 700: '#1d4ed8', 800: '#1e40af', 900: '#1e3a8a', 950: '#172554',
    })
  })

  it('les dix thèmes du plan sont là, identifiants uniques, échelle complète', () => {
    expect(THEMES.map((t) => t.id)).toEqual([
      'neutre', 'nouvel-an', 'epiphanie', 'chandeleur', 'mardi-gras',
      'paques', 'ete', 'rentree', 'halloween', 'noel',
    ])
    for (const t of THEMES) {
      expect(Object.keys(t.accent).sort()).toEqual([...NUANCES].sort())
      for (const v of Object.values(t.accent)) expect(v).toMatch(/^#[0-9a-f]{6}$/)
    }
  })

  // Seuils : 4,5 = texte courant (WCAG AA) ; 3 = gros texte / bouton (le bleu-500 de Tailwind
  // lui-même est à 3,7 sous du blanc, c'est le plancher actuel de l'appli).
  describe.each(THEMES.map((t) => [t.id, t] as const))('%s', (_id, t) => {
    const a = t.accent
    it('clair : texte 600 et 700 sur blanc, blanc sur bouton 600 et 700', () => {
      expect(contraste(a['600'], BLANC)).toBeGreaterThanOrEqual(4.5)
      expect(contraste(a['700'], BLANC)).toBeGreaterThanOrEqual(4.5)
    })
    it('clair : texte 700 sur fond 50, 800 sur fond 100 (pastilles, bandeaux)', () => {
      expect(contraste(a['700'], a['50'])).toBeGreaterThanOrEqual(4.5)
      expect(contraste(a['800'], a['100'])).toBeGreaterThanOrEqual(4.5)
    })
    it('clair : blanc sur bouton 500 reste lisible en gros', () => {
      expect(contraste(a['500'], BLANC)).toBeGreaterThanOrEqual(3)
    })
    it('sombre : texte 400 sur fond gris-900, 300 sur gris-800', () => {
      expect(contraste(a['400'], GRIS_900)).toBeGreaterThanOrEqual(4.5)
      expect(contraste(a['300'], GRIS_800)).toBeGreaterThanOrEqual(4.5)
    })
    it('sombre : texte 200 sur fond 900 (pastilles dark:bg-blue-900)', () => {
      expect(contraste(a['200'], a['900'])).toBeGreaterThanOrEqual(4.5)
    })
  })
})

describe('variables CSS', () => {
  it('canaux() donne la forme « r g b » attendue par rgb(var(--x) / <alpha-value>)', () => {
    expect(canaux('#2563eb')).toBe('37 99 235')
    expect(canaux('#ffffff')).toBe('255 255 255')
  })

  it(':root porte le thème Neutre, chaque autre thème a son sélecteur html[data-theme]', () => {
    const r = reglesCss()
    expect(r[':root']['--accent-600']).toBe('37 99 235')
    expect(Object.keys(r)).toHaveLength(THEMES.length)
    expect(r['html[data-theme="noel"]']).toEqual(variablesDuTheme(THEMES.find((t) => t.id === 'noel')!))
  })
})
