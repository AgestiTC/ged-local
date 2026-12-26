/**
 * Tests — menus par personne, étape 3 (plan docs/plan-menus-par-personne.md) : l'écran suit les menus fermés.
 * Fonctions pures seulement : menu filtré, page fermée (module d'un chemin), blocs croisés, cases de l'écran.
 * Le serveur reste la barrière (tests backend/tests/test_modules_fermes.py).
 */
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { MENU, MODULES, entreesVisibles, moduleDuChemin, moduleOuvert } from '../../components/layout/menuDefinition'
import { PAGE_AIDE, basculer, parTheme } from '../../components/settings/MenusEtOutils'
import type { ModulePersonne } from '../../api'

const base = { admin: false, bookstack: true, huggingface: true, pageAdmin: true }
const visibles = (ctx: typeof base & { modulesFermes?: string[]; enfant?: boolean }) =>
  MENU.flatMap(g => entreesVisibles(g, ctx)).map(e => e.id)

describe('menu filtré par les menus fermés', () => {
  it('une entrée fermée disparaît, les autres restent', () => {
    const vus = visibles({ ...base, modulesFermes: ['mails', 'scans'] })
    expect(vus).not.toContain('mails')
    expect(vus).not.toContain('scans')
    expect(vus).toEqual(expect.arrayContaining(['creer', 'ged', 'agenda', 'taches', 'wiki']))
  })

  it('sans fermeture : exactement le menu du rôle', () => {
    expect(visibles({ ...base, modulesFermes: [] })).toEqual(visibles(base))
  })

  it('un groupe dont tout est fermé n\'est plus dessiné', () => {
    const comm = MENU.find(g => g.id === 'communication')!
    expect(entreesVisibles(comm, { ...base, modulesFermes: ['mails', 'agenda', 'taches', 'contacts'] })).toEqual([])
  })
})

describe('module d\'une page (garde de MainLayout)', () => {
  it.each([
    ['/', 'creer'], ['/ged', 'ged'], ['/mails', 'mails'], ['/mails/boites', 'mails'],
    ['/dossiers', 'dossiers'], ['/dossiers/budget', 'dossiers'], ['/dossiers/ia-internet', 'dossiers'],
    ['/wiki', 'wiki'], ['/wiki/livres/3', 'wiki'], ['/wiki/propositions', 'wiki'], ['/doc-applications', 'wiki'],
    ['/admin', 'admin'], ['/taches', 'taches'],
  ])('%s → %s', (chemin, attendu) => {
    expect(moduleDuChemin(chemin)).toBe(attendu)
  })

  it.each(['/apparence', '/cles-acces', '/settings', '/logs', '/doublons', '/page-inconnue'])(
    '%s ne relève d\'aucun module fermable', chemin => {
      expect(moduleDuChemin(chemin)).toBeNull()
    })

  it('« / » n\'avale pas les autres pages (Créer fermé ne ferme pas la GED)', () => {
    expect(moduleDuChemin('/ged')).not.toBe('creer')
  })
})

describe('blocs croisés (useModuleOuvert)', () => {
  it('fermé pour la personne → caché', () => {
    expect(moduleOuvert('liens', { modulesFermes: ['liens'] })).toBe(false)
    expect(moduleOuvert('liens', { modulesFermes: ['mails'] })).toBe(true)
  })

  it('enfant : les modules du foyer sont déjà fermés, les autres restent', () => {
    expect(moduleOuvert('contacts', { enfant: true })).toBe(false)
    expect(moduleOuvert('wiki', { enfant: true })).toBe(true)
  })
})

describe('catalogue aligné sur le serveur', () => {
  it('les modules du menu sont ceux de modules_acces.py, dans le même ordre', () => {
    const py = readFileSync(join(__dirname, '..', '..', '..', '..', 'backend', 'services', 'modules_acces.py'), 'utf-8')
    const ids = Array.from(py.matchAll(/^ {4}Module\("([a-z]+)"/gm)).map(m => m[1])
    expect(MODULES.map(e => e.id)).toEqual(ids)
  })
})

describe('écran « Menus et outils »', () => {
  const m = (id: string, theme: string): ModulePersonne => ({ id, libelle: id, theme, ferme: false, raison: null })

  it('groupe par thème dans l\'ordre du catalogue', () => {
    const g = parTheme([m('ged', 'Documents'), m('scans', 'Documents'), m('mails', 'Communication'), m('liens', 'Documents')])
    expect(g.map(x => [x.theme, x.modules.map(y => y.id)])).toEqual([
      ['Documents', ['ged', 'scans', 'liens']], ['Communication', ['mails']],
    ])
  })

  it('décocher ferme, cocher rouvre, sans doublon', () => {
    expect(basculer(['scans'], 'mails', false)).toEqual(['mails', 'scans'])
    expect(basculer(['mails', 'scans'], 'mails', true)).toEqual(['scans'])
    expect(basculer(['mails'], 'mails', false)).toEqual(['mails'])
  })
})

describe('aide (étape 4)', () => {
  it('le lien vise le titre exact de la page d\'aide (docs/aide/acces-et-partage.md, page wiki 292)', () => {
    const md = readFileSync(join(__dirname, '..', '..', '..', '..', 'docs', 'aide', 'acces-et-partage.md'), 'utf-8')
    expect(md.split('\n')[0]).toBe(`# ${PAGE_AIDE}`)
    expect(md).toContain('## Fermer des menus à une personne')
  })
})
