import { describe, expect, it } from 'vitest'
import { alerteTitre, cibleParDefaut, nomSansExtension, peutPublierAuWiki, sansSaPage } from './wikiTitre'

const page = { id: 7, titre: 'Mon tuto', livre: 'Atelier', url: 'https://wiki.exemple.test/link/7' }

describe('alerteTitre — ce que la fenêtre dit du titre', () => {
  it('aucune réponse ou aucun doublon : rien', () => {
    expect(alerteTitre(null)).toBeNull()
    expect(alerteTitre({ verifie: true, motif: null, existe: false, pages: [] })).toBeNull()
  })
  it('un doublon : le livre est cité', () => {
    expect(alerteTitre({ verifie: true, motif: null, existe: true, pages: [page] }))
      .toEqual({ niveau: 'doublon', texte: 'Une page porte déjà ce titre dans « Atelier ».' })
  })
  it('plusieurs doublons : leur nombre', () => {
    expect(alerteTitre({ verifie: true, motif: null, existe: true, pages: [page, { ...page, id: 8 }] })?.texte)
      .toBe('2 pages portent déjà ce titre.')
  })
  it('wiki injoignable : on le dit, sans bloquer', () => {
    expect(alerteTitre({ verifie: false, motif: 'BookStack injoignable : délai dépassé', existe: false, pages: [] }))
      .toEqual({ niveau: 'inconnu', texte: 'Titre non vérifié (BookStack injoignable : délai dépassé)' })
  })
})

describe('publier depuis une fiche', () => {
  it('seulement un document dont le texte est extrait', () => {
    expect(peutPublierAuWiki('enriched')).toBe(true)
    expect(peutPublierAuWiki('extracted')).toBe(true)
    expect(peutPublierAuWiki('catalogued')).toBe(false)
    expect(peutPublierAuWiki('pending')).toBe(false)
    expect(peutPublierAuWiki(undefined)).toBe(false)
  })
  it('le titre proposé perd l\'extension', () => {
    expect(nomSansExtension('Notice four.pdf')).toBe('Notice four')
    expect(nomSansExtension('Archive.tar')).toBe('Archive')
    expect(nomSansExtension('Sans extension')).toBe('Sans extension')
  })
})

describe('republier et livre par défaut', () => {
  it('la page du document n\'est pas son propre doublon', () => {
    const v = { verifie: true, motif: null, existe: true, pages: [page] }
    expect(sansSaPage(v, 7)).toEqual({ verifie: true, motif: null, existe: false, pages: [] })
    expect(sansSaPage(v, 99)?.existe).toBe(true)
    expect(sansSaPage(v, null)).toBe(v)
  })
  it('le dernier emplacement, seulement s\'il existe encore', () => {
    const options = [{ value: 'book:3' }, { value: 'chapter:9' }]
    expect(cibleParDefaut('chapter:9', options)).toBe('chapter:9')
    expect(cibleParDefaut('book:404', options)).toBe('')
    expect(cibleParDefaut(null, options)).toBe('')
  })
})
