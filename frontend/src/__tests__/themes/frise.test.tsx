/**
 * Frises de saison : guirlande qui PEND sur la barre (plus de bande grise), SVG embarqué seulement.
 */
import { describe, it, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { DECORS, Frise } from '../../themes/Frise'

const IDS = Object.keys(DECORS)
const rendu = (id: string) => renderToStaticMarkup(<Frise theme={id} />)

describe('frises de saison', () => {
  it('9 thèmes décorés', () => {
    expect([...IDS].sort()).toEqual(['chandeleur', 'epiphanie', 'ete', 'halloween', 'mardi-gras', 'nouvel-an', 'noel', 'paques', 'rentree'].sort())
  })

  it('neutre et thème inconnu : rien', () => {
    expect(rendu('neutre')).toBe('')
    expect(rendu('inconnu')).toBe('')
  })

  describe.each(IDS)('%s', (id) => {
    const html = rendu(id)

    it('rend un SVG à motif répété, repérable par data-frise', () => {
      expect(html).toContain(`data-frise="${id}"`)
      expect(html).toContain('<svg')
      expect(html).toContain('<pattern')
    })

    it('n’est plus une bande grise : ni fond ni bordure', () => {
      expect(html).not.toContain('bg-gray-50')
      expect(html).not.toMatch(/border-b|border-gray/)
    })

    it('pend sans décaler la mise en page, laisse passer les clics, reste décorative et cachée sous sm', () => {
      expect(html).toContain('h-0')
      expect(html).toContain('absolute')
      expect(html).toContain('pointer-events-none')
      expect(html).toContain('aria-hidden="true"')
      expect(html).toContain('hidden sm:block')
    })

    it('aucune image ni adresse externe (CSP, 100 % local)', () => {
      const sansNs = html.replace('xmlns="http://www.w3.org/2000/svg"', '')
      expect(sansNs).not.toMatch(/<image|<img|href=|xlink|https?:|url\(['"]?http/)
    })

    it('motif assez dense', () => {
      const formes = html.match(/<(path|circle|ellipse|rect|polygon|line)\b/g) ?? []
      expect(formes.length).toBeGreaterThanOrEqual(12)
    })
  })

  it('Noël : vraie guirlande (plusieurs verts, rouge, or, tuile large)', () => {
    const html = rendu('noel')
    const verts = new Set((html.match(/#(?:15|16|1a|22|2d|3f|4a|65|86)[0-9a-f]{4}/gi) ?? []).map(c => c.toLowerCase()))
    expect(verts.size).toBeGreaterThanOrEqual(3)
    expect(html).toMatch(/#dc2626/i)
    expect(html).toMatch(/#eab308|#facc15|#fbbf24/i)
    const l = Number(/<pattern[^>]*width="(\d+)"/.exec(html)?.[1])
    const h = Number(/<pattern[^>]*height="(\d+)"/.exec(html)?.[1])
    expect(l).toBeGreaterThanOrEqual(80)
    expect(l).toBeLessThanOrEqual(100)
    expect(h).toBeGreaterThanOrEqual(22)
    expect(h).toBeLessThanOrEqual(30)
  })
})
