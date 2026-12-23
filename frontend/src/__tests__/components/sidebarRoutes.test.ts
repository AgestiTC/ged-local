/**
 * Tests — le menu principal et App.tsx disent la même chose (plan cohérence, étape 7).
 * La définition du menu est une donnée pure : on la compare aux routes déclarées, sans rendu.
 */
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { MENU, entreesVisibles, cheminsDuMenu } from '../../components/layout/menuDefinition'
import { CHEMINS_ADMIN, CHEMINS_FERMES_ENFANTS, cheminFermeEnfant, cheminReserveAdmin, libelleRole } from '../../utils/acces'

const SRC = join(__dirname, '..', '..')
const routesApp = Array.from(readFileSync(join(SRC, 'App.tsx'), 'utf-8').matchAll(/<Route\s+path="([^"]+)"/g))
  .map(m => (m[1] === '*' ? '*' : '/' + m[1].replace(/^\//, '')))
const toutes = ['/', ...routesApp]   // la route index (Créer) n'a pas de `path`

// Sous-écrans : atteints depuis une page du menu, pas depuis le menu.
const estSousEcran = (p: string) =>
  p === '*' || p === '/mails/boites' || p === '/cles-acces' || p === '/apparence' || p === '/reorganiser' || p.startsWith('/presentation/') ||
  p.startsWith('/dossiers/') || (p.startsWith('/wiki/') && p !== '/wiki/livres')

describe('menu ↔ routes', () => {
  const chemins = cheminsDuMenu()

  it('chaque route de App.tsx (hors sous-écrans) a une entrée de menu', () => {
    const sansEntree = toutes.filter(p => !estSousEcran(p)).filter(p => !chemins.includes(p))
    expect(sansEntree).toEqual([])
  })

  it('chaque entrée du menu mène à une route existante', () => {
    expect(chemins.filter(c => !toutes.includes(c))).toEqual([])
  })

  it('une route n\'a qu\'une seule entrée', () => {
    expect(new Set(chemins).size).toBe(chemins.length)
  })

  it('suit le menu cible : groupes et ordre', () => {
    const tout = { admin: true, bookstack: true, huggingface: true, pageAdmin: true }
    expect(MENU.map(g => g.id)).toEqual(['creer', 'documents', 'communication', 'personnel', 'telechargements', 'integrations', 'administration'])
    const noms = (id: string) => entreesVisibles(MENU.find(g => g.id === id)!, tout).map(e => e.label)
    expect(noms('documents')).toEqual(['GED', 'Scans', 'REMARKABLE', 'PLAUD', 'Regroupements', 'Liens', 'Doublons', 'Rangement'])
    expect(noms('communication')).toEqual(['Mails', 'Agenda', 'Tâches', 'Contacts'])
    expect(noms('personnel')).toEqual(['Dossiers'])
    expect(noms('telechargements')).toEqual(['Chercher un média — lycostorrent', 'Transferts — SeedMover'])
    expect(noms('integrations')).toEqual(['Wiki', 'HuggingFace'])
    expect(noms('administration')).toEqual(['Administration', 'Journaux', 'Paramètres'])
  })

  it('un seul libellé pour /doc-applications : « Réception des docs », sous Wiki', () => {
    const libelles: string[] = []
    const wiki = MENU.flatMap(g => g.entrees).find(e => e.id === 'wiki')!
    for (const g of MENU) for (const e of g.entrees) {
      if (e.to === '/doc-applications') libelles.push(e.label)
      for (const s of e.sousEntrees ?? []) if (s.to === '/doc-applications') libelles.push(s.label)
    }
    expect(libelles).toEqual(['Réception des docs'])
    expect(wiki.sousEntrees!.some(s => s.to === '/doc-applications')).toBe(true)
  })

  it('sans BookStack, Wiki ne garde que « Réception des docs »', () => {
    const integ = MENU.find(g => g.id === 'integrations')!
    const wiki = entreesVisibles(integ, { admin: true, bookstack: false, huggingface: false, pageAdmin: false })
      .find(e => e.id === 'wiki')!
    expect(wiki.sousEntrees!.map(s => s.label)).toEqual(['Réception des docs'])
  })

  it('un utilisateur ne voit ni Doublons, ni Rangement, ni Journaux, ni Paramètres', () => {
    const vus = MENU.flatMap(g => entreesVisibles(g, { admin: false, bookstack: true, huggingface: true, pageAdmin: true }))
      .map(e => e.label)
    for (const interdit of ['Doublons', 'Rangement', 'Journaux', 'Paramètres', 'HuggingFace', 'Chercher un média — lycostorrent', 'Transferts — SeedMover']) {
      expect(vus).not.toContain(interdit)
    }
    // La page Administration reste ouverte : elle porte l'aide à la déclaration (décision v1.147.0).
    expect(vus).toContain('Administration')
  })

  it('un groupe sans entrée visible disparaît (administration pour un utilisateur)', () => {
    const g = MENU.find(x => x.id === 'administration')!
    expect(entreesVisibles(g, { admin: false, bookstack: false, huggingface: false, pageAdmin: false })).toEqual([])
  })
})

describe('CHEMINS_ADMIN', () => {
  it('= exactement les pages réservées du menu (+ redirections exclues)', () => {
    expect([...CHEMINS_ADMIN].sort()).toEqual(['/doublons', '/huggingface', '/logs', '/medias', '/plaud', '/rangement', '/remarkable', '/settings', '/telechargements'])
  })

  it('toute entrée marquée admin est gardée, et inversement', () => {
    const marquees = MENU.flatMap(g => g.entrees).filter(e => e.admin).map(e => e.to).sort()
    expect(marquees).toEqual([...CHEMINS_ADMIN].sort())
    for (const c of CHEMINS_ADMIN) expect(cheminReserveAdmin(c)).toBe(true)
  })
})

describe('rôle « enfant » (plan accès par dossier, étape 1)', () => {
  it('toute entrée marquée adulte est fermée aux enfants, et inversement', () => {
    const marquees = MENU.flatMap(g => g.entrees).filter(e => e.adulte).map(e => e.to).sort()
    expect(marquees).toEqual([...CHEMINS_FERMES_ENFANTS].sort())
    for (const c of CHEMINS_FERMES_ENFANTS) expect(cheminFermeEnfant(c)).toBe(true)
    expect(cheminFermeEnfant('/dossiers/devenir-parent')).toBe(true)
    expect(cheminFermeEnfant('/ged')).toBe(false)
  })

  it('un enfant garde Créer, la GED et le wiki, mais ni mails, ni agenda, ni Dossiers', () => {
    const vus = MENU.flatMap(g => entreesVisibles(g, { admin: false, enfant: true, bookstack: true, huggingface: true, pageAdmin: true }))
      .map(e => e.label)
    expect(vus).toEqual(['Créer', 'GED', 'Scans', 'Regroupements', 'Liens', 'Wiki'])
  })

  it('libellé du rôle', () => {
    expect(libelleRole('enfant')).toBe('Enfant')
    expect(libelleRole('utilisateur')).toBe('Utilisateur')
    expect(libelleRole('admin')).toBe('Administrateur')
  })
})
