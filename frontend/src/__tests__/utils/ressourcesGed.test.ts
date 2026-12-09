import { describe, expect, it } from 'vitest'
import { annonceLectureFlux, dureeLisible, libelleEpisodes, libelleIndexation, libellePropositions, lienDossier, urlHttp } from '../../utils/ressourcesGed'

describe('lienDossier', () => {
  it('mène au dossier de la ressource, filtré sur son titre', () => {
    expect(lienDossier({ titre: 'La Matrescence', dossier: { slug: 'devenir-parent' } }))
      .toBe('/dossiers/devenir-parent?chercher=La%20Matrescence')
  })
  it('encode les caractères qui casseraient l’adresse', () => {
    expect(lienDossier({ titre: 'A & B ?', dossier: { slug: 'x' } })).toBe('/dossiers/x?chercher=A%20%26%20B%20%3F')
  })
})

describe('libelleIndexation', () => {
  it('dit ce qui reste à faire', () => {
    expect(libelleIndexation(null)).toBe('')
    expect(libelleIndexation({ total: 0, a_jour: 0, a_indexer: 0 })).toBe('Aucune ressource à indexer.')
    expect(libelleIndexation({ total: 25, a_jour: 25, a_indexer: 0 })).toContain('Les 25 ressources')
    expect(libelleIndexation({ total: 25, a_jour: 0, a_indexer: 25 })).toContain('que par leurs mots')
    expect(libelleIndexation({ total: 25, a_jour: 20, a_indexer: 5 })).toBe('20 sur 25 indexées — 5 à (re)faire.')
  })
})

describe('épisodes', () => {
  const base = { podcasts: 25, avec_flux: 17, sans_flux: ['A'], episodes: 0, indexes: 0, derniere_lecture: null }
  it('dureeLisible', () => {
    expect(dureeLisible(null)).toBe('')
    expect(dureeLisible(1800)).toBe('30 min')
    expect(dureeLisible(3723)).toBe('1 h 02')
  })
  it('annonce le nombre d’éditeurs contactés et ce qui sort', () => {
    expect(annonceLectureFlux(base)).toContain('17 éditeurs')
    expect(annonceLectureFlux(base)).toContain('Seules les adresses des flux sortent')
    expect(annonceLectureFlux({ ...base, avec_flux: 1 })).toContain('1 éditeur de podcasts pour lire son flux')
  })
  it('dit l’état et l’âge de l’index', () => {
    expect(libelleEpisodes({ ...base, podcasts: 0 })).toBe('Aucun podcast dans ce dossier.')
    expect(libelleEpisodes({ ...base, avec_flux: 0 })).toContain('Aucun des 25 podcasts')
    expect(libelleEpisodes(base)).toBe('Épisodes jamais lus.')
    const ref = new Date('2026-12-09T12:00:00Z')
    expect(libelleEpisodes({ ...base, episodes: 480, indexes: 100, derniere_lecture: '2026-12-06T10:00:00Z' }, ref))
      .toBe('480 épisodes gardés, lus il y a 3 jours — 100 cherchables par le sens.')
  })
})

describe('libellePropositions', () => {
  it('dit ce qui est proposé et rappelle que rien ne part seul', () => {
    expect(libellePropositions({ par_le_sens: true, ressources: [1], episodes: [1, 2] }))
      .toBe('3 propositions de vos dossiers — rien n’est lancé sans votre clic.')
  })
  it('dit quand il n’y a rien, et quand l’IA locale manquait', () => {
    expect(libellePropositions({ par_le_sens: false, ressources: [], episodes: [] }))
      .toBe('Rien dans vos dossiers sur ce sujet (par les mots seulement : IA locale indisponible).')
  })
})

describe('urlHttp', () => {
  it('ne garde que http(s)', () => {
    expect(urlHttp('https://exemple.invalid/a')).toBe('https://exemple.invalid/a')
    for (const u of ['javascript:alert(1)', 'data:text/html,x', 'JaVaScRiPt:alert(1)', 'pas une url', '', null, undefined]) {
      expect(urlHttp(u)).toBeUndefined()
    }
  })
})
