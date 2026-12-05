/**
 * Tests — options du tableau de l'explorateur (étape 8) : part masquable, cases indéterminées,
 * dossiers sans descente, case d'en-tête retirable, classe de ligne, section seule sans cartes.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import TableauDossiers from '../../components/explorateur/TableauDossiers'
import ExplorateurDossiers from '../../components/explorateur/ExplorateurDossiers'
import type { LigneDossier } from '../../components/explorateur/types'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const ligne = (nom: string, poids = 1): LigneDossier =>
  ({ chemin: `/${nom}`, nom, est_dossier: true, poids, pourcent: 50 })

let hote: HTMLDivElement
let racine: Root
beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = (el: React.ReactElement) => act(() => { racine.render(el) })
const enTetes = () => Array.from(hote.querySelectorAll('th')).map(t => (t.textContent ?? '').trim())

describe('TableauDossiers — options', () => {
  it('afficherPart false : pas d’en-tête Part ni de barre', () => {
    rendre(<TableauDossiers lignes={[ligne('a')]} colonnes={[]} afficherPart={false} />)
    expect(enTetes()).not.toContain('Part')
    expect(hote.textContent).not.toContain('50 %')
    rendre(<TableauDossiers lignes={[ligne('a')]} colonnes={[]} />)
    expect(enTetes()).toContain('Part')
  })

  it('partiels : la case de la ligne est indéterminée, sauf si elle est cochée', () => {
    rendre(<TableauDossiers lignes={[ligne('a'), ligne('b')]} colonnes={[]} mode="multiple"
      selection={{ choisis: new Set(['/b']), partiels: new Set(['/a', '/b']), onChanger: () => undefined }} />)
    const a = hote.querySelector('input[aria-label="Cocher a"]') as HTMLInputElement
    const b = hote.querySelector('input[aria-label="Cocher b"]') as HTMLInputElement
    expect(a.indeterminate).toBe(true)
    expect(b.indeterminate).toBe(false)
    expect(b.checked).toBe(true)
  })

  it('sans onOuvrir : le nom d’un dossier n’est pas un bouton', () => {
    rendre(<TableauDossiers lignes={[ligne('a')]} colonnes={[]} />)
    expect(hote.querySelector('tbody button')).toBeNull()
    expect(hote.querySelector('tbody td')?.textContent).toContain('a')
    const ouvrir = vi.fn()
    rendre(<TableauDossiers lignes={[ligne('a')]} colonnes={[]} onOuvrir={ouvrir} />)
    act(() => { (hote.querySelector('tbody button') as HTMLButtonElement).click() })
    expect(ouvrir).toHaveBeenCalledOnce()
  })

  it('caseEnTete false : plus de case « Tout cocher »', () => {
    const selection = { choisis: new Set<string>(), onChanger: () => undefined }
    rendre(<TableauDossiers lignes={[ligne('a')]} colonnes={[]} mode="multiple" selection={selection} />)
    expect(hote.querySelector('input[aria-label="Tout cocher dans ce dossier"]')).not.toBeNull()
    rendre(<TableauDossiers lignes={[ligne('a')]} colonnes={[]} mode="multiple" selection={selection} caseEnTete={false} />)
    expect(hote.querySelector('input[aria-label="Tout cocher dans ce dossier"]')).toBeNull()
    expect(hote.querySelector('input[aria-label="Cocher a"]')).not.toBeNull()
  })

  it('classeLigne s’applique à la ligne', () => {
    rendre(<TableauDossiers lignes={[ligne('a'), ligne('b')]} colonnes={[]}
      classeLigne={l => (l.nom === 'a' ? 'bg-red-50' : undefined)} />)
    const trs = Array.from(hote.querySelectorAll('tbody tr'))
    expect(trs.filter(t => t.className.includes('bg-red-50'))).toHaveLength(1)
  })
})

describe('ExplorateurDossiers sans cartes', () => {
  it('ne rend que la section (pas de liste Emplacements, pas d’aside)', () => {
    rendre(<ExplorateurDossiers fil={[{ libelle: 'Racine', chemin: '' }]} onAller={() => undefined}
      classeDefilement="max-h-56" tableau={{ lignes: [ligne('a')], colonnes: [] }} />)
    expect(hote.querySelector('ul[aria-label="Emplacements"]')).toBeNull()
    expect(hote.querySelector('aside')).toBeNull()
    expect(hote.querySelector('section')).not.toBeNull()
    expect(hote.querySelector('.max-h-56 table')).not.toBeNull()
  })
})
