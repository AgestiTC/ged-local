/**
 * Étape 4 — catalogue des thèmes, frises, particules, thème affiché (fixe / calendrier / IA).
 */
import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { renderToStaticMarkup } from 'react-dom/server'
import { DECORS, Frise, Particules } from '../../themes/Frise'
import { THEMES } from '../../themes/palettes.js'
import {
  CLE_THEME_DU_JOUR, PREFERENCES_PAR_DEFAUT, appliquerTheme, jourIso, themeAffiche,
} from '../../stores/apparenceStore'

const j = (a: number, m: number, d: number) => new Date(a, m - 1, d, 12)

describe('catalogue', () => {
  it('chaque thème hors Neutre a sa frise, et aucune frise ne vise un thème inconnu', () => {
    const ids = THEMES.map(t => t.id)
    expect(Object.keys(DECORS).sort()).toEqual(ids.filter(i => i !== 'neutre').sort())
    for (const d of Object.values(DECORS)) expect(d.libelle.length).toBeGreaterThan(3)
  })

  it('frise : SVG embarqué (aucune image chargée), cachée sur téléphone ; rien pour Neutre', () => {
    const html = renderToStaticMarkup(<Frise theme="noel" />)
    expect(html).toContain('<svg')
    expect(html).toContain('hidden sm:block')
    expect(html).toContain('aria-hidden="true"')
    expect(html).not.toMatch(/<img|href=|url\(http/)
    expect(renderToStaticMarkup(<Frise theme="neutre" />)).toBe('')
  })

  it('particules : neige à Noël, confettis au Jour de l’an, rien en été ; jamais de clic capté', () => {
    expect(renderToStaticMarkup(<Particules theme="noel" />)).toContain('data-particules="neige"')
    expect(renderToStaticMarkup(<Particules theme="nouvel-an" />)).toContain('data-particules="confettis"')
    expect(renderToStaticMarkup(<Particules theme="ete" />)).toBe('')
    expect(renderToStaticMarkup(<Particules theme="noel" />)).toContain('pointer-events-none')
  })

  it('les particules s’arrêtent quand le système demande de réduire les animations', () => {
    const css = readFileSync(resolve(__dirname, '../../index.css'), 'utf-8')
    expect(css).toMatch(/@media \(prefers-reduced-motion: reduce\)\s*\{\s*\.particules\s*\{\s*display:\s*none/)
  })
})

describe('thème affiché', () => {
  const p = PREFERENCES_PAR_DEFAUT

  it('par défaut, le calendrier décide', () => {
    expect(themeAffiche(p, null, j(2026, 12, 24))).toBe('noel')
    expect(themeAffiche(p, null, j(2026, 5, 15))).toBe('neutre')
  })

  it('mode fixe : le thème choisi, ou Neutre s’il n’existe pas', () => {
    expect(themeAffiche({ ...p, mode: 'fixe', themeFixe: 'halloween' }, null, j(2026, 12, 24))).toBe('halloween')
    expect(themeAffiche({ ...p, mode: 'fixe', themeFixe: 'inconnu' }, null, j(2026, 12, 24))).toBe('neutre')
  })

  it('choix de l’IA : retenu pour CE jour et s’il est dans la liste ; sinon le calendrier', () => {
    const jour = j(2026, 12, 15)
    expect(themeAffiche(p, { jour: jourIso(jour), theme: 'nouvel-an' }, jour)).toBe('nouvel-an')
    expect(themeAffiche(p, { jour: '2026-12-14', theme: 'nouvel-an' }, jour)).toBe('noel')
    expect(themeAffiche(p, { jour: jourIso(jour), theme: 'saint-valentin' }, jour)).toBe('noel')
  })

  it('des plages modifiées par l’utilisateur priment sur l’IA', () => {
    const jour = j(2026, 12, 10)
    const plages = { noel: { debut: { type: 'fixe', mois: 12, jour: 20 }, fin: { type: 'fixe', mois: 12, jour: 26 } } }
    expect(themeAffiche({ ...p, plages }, { jour: jourIso(jour), theme: 'noel' }, jour)).toBe('neutre')
  })
})

describe('application et anti-flash', () => {
  beforeEach(() => { localStorage.clear(); delete document.documentElement.dataset.theme })
  afterEach(() => { delete document.documentElement.dataset.theme })

  it('pose data-theme et le recopie ; Neutre retire l’attribut', () => {
    appliquerTheme('halloween')
    expect(document.documentElement.dataset.theme).toBe('halloween')
    expect(localStorage.getItem(CLE_THEME_DU_JOUR)).toBe('halloween')
    appliquerTheme('neutre')
    expect(document.documentElement.dataset.theme).toBeUndefined()
    expect(localStorage.getItem(CLE_THEME_DU_JOUR)).toBe('neutre')
  })

  it('le script de index.html lit la même clé', () => {
    const html = readFileSync(resolve(__dirname, '../../../index.html'), 'utf-8')
    expect(html).toContain(`getItem('${CLE_THEME_DU_JOUR}')`)
  })
})
