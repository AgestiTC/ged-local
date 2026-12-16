/**
 * Neige et confettis : SEULEMENT dans la barre du haut (demande du 16/12/2026), plus sur tout l'écran.
 * MainLayout ne monte plus la couche plein écran ; la barre garde la sienne (zone="barre").
 */
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const lire = (chemin: string) => readFileSync(resolve(__dirname, '../../', chemin), 'utf-8')

describe('particules dans la barre seulement', () => {
  it('MainLayout ne monte plus de neige ni de confettis sur tout l’écran', () => {
    expect(lire('components/layout/MainLayout.tsx')).not.toMatch(/<Particules\b/)
  })

  it('la barre du haut garde les siennes', () => {
    expect(lire('components/layout/BarreNavigation.tsx')).toMatch(/<Particules theme=\{theme\} zone="barre" \/>/)
  })

  it('le réglage dit où elles tombent', () => {
    expect(lire('components/settings/ReglagesApparence.tsx')).toMatch(/dans la barre du haut/)
  })
})
