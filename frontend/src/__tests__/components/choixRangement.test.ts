/**
 * Tests — Rangement : choisir ce qu'on range (demande de Thomas, 14/11/2026).
 * Un dossier limite la liste, le calcul et le lot ; seules les lignes cochées de l'aperçu entrent dans le lot.
 */
import { describe, it, expect } from 'vitest'
import { cleNom, dansLeDossier, decouperSaisie, dossiersProposables, filtrerNoms, lienPlan, nomReel, normaliserDossier,
  resoudreChemin, selectionLot } from '../../components/rangement/choixRangement'
import type { OperationLot } from '../../api/inventaire'

const op = (proposition_id: number, source: string, taille: number) =>
  ({ proposition_id, source, dossier: 'X', nom: source, renomme: false, est_dossier: false, taille }) as OperationLot

describe('le dossier choisi', () => {
  it('se normalise', () => {
    expect(normaliserDossier(' /Tom/Factures/ ')).toBe('Tom/Factures')
    expect(normaliserDossier('Tom\\Factures')).toBe('Tom/Factures')
    expect(normaliserDossier('/')).toBe('')
  })
  it('ne confond pas « Films » et « Films2 »', () => {
    expect(dansLeDossier('Films/X', 'Films')).toBe(true)
    expect(dansLeDossier('Films', 'Films/')).toBe(true)
    expect(dansLeDossier('Films2/X', 'Films')).toBe(false)
    expect(dansLeDossier('roman.epub', '')).toBe(true)
  })
  it('propose les dossiers parents, sur deux niveaux', () => {
    expect(dossiersProposables(['roman.epub', 'Films/A', 'Series/Dark/S01', 'Series/Dark/S02'])).toEqual(
      ['Films', 'Series', 'Series/Dark'])
  })
})

describe('les cases cochées', () => {
  // Un pack de série vidé = plusieurs opérations pour UNE proposition, donc une seule case.
  const ops = [op(1, 'Pack/e1.mkv', 100), op(1, 'Pack/e2.mkv', 100), op(2, 'roman.epub', 40)]
  it('tout coché : tout le lot', () => {
    expect(selectionLot(ops, new Set([1, 2]))).toEqual({ ids: [1, 2], nb: 3, octets: 240 })
  })
  it('une case décochée : sa proposition sort entière', () => {
    expect(selectionLot(ops, new Set([2]))).toEqual({ ids: [2], nb: 1, octets: 40 })
  })
  it('rien de coché : rien à ranger', () => {
    expect(selectionLot(ops, new Set())).toEqual({ ids: [], nb: 0, octets: 0 })
  })
})

// Saisie du dossier (24/11/2026) : « serie/ncis » doit trouver « Series/NCIS ».

describe('la saisie du dossier', () => {
  const arbre: Record<string, string[]> = {
    '': ['Films', 'Series', 'Séries-anciennes'],
    Series: ['NCIS', 'NCIS Origins', 'Arcane'],
    'Series/NCIS': ['NCIS', 'NCIS Origins', 'Tony&Ziva'],
  }
  const lister = async (parent: string) => arbre[parent] ?? []

  it('ignore la casse et les accents', () => {
    expect(cleNom('Séries')).toBe('series')
    expect(nomReel('ncis', arbre.Series)).toBe('NCIS')               // égal avant « commence par »
    expect(nomReel('serie', arbre[''])).toBe('Series')                // le plus court qui commence par « serie »
    expect(nomReel('s', ['Series', 'Sports'])).toBeNull()             // ambigu : deux aussi courts
    expect(nomReel('rien', arbre[''])).toBeNull()
  })
  it('se découpe en parents et fragment', () => {
    expect(decouperSaisie('Series/nc')).toEqual({ parents: ['Series'], fragment: 'nc' })
    expect(decouperSaisie('/Series/')).toEqual({ parents: ['Series'], fragment: '' })
    expect(decouperSaisie('serie')).toEqual({ parents: [], fragment: 'serie' })
  })
  it('propose ceux qui commencent par la frappe d\'abord', () => {
    expect(filtrerNoms(['Tony&Ziva', 'NCIS Origins', 'NCIS'], 'nc')).toEqual(['NCIS', 'NCIS Origins'])
    expect(filtrerNoms(['Arcane', 'NCIS', 'Lost Origins'], 'origin')).toEqual(['Lost Origins'])
    expect(filtrerNoms(['B', 'A'], '')).toEqual(['A', 'B'])
  })
  it('résout « serie/ncis » en « Series/NCIS »', async () => {
    expect(await resoudreChemin(['serie', 'ncis'], lister)).toBe('Series/NCIS')
    expect(await resoudreChemin(['series', 'ncis', 'tony'], lister)).toBe('Series/NCIS/Tony&Ziva')
    expect(await resoudreChemin(['series', 'inconnu'], lister)).toBeNull()
  })
  it('mène au Plan de classement filtré', () => {
    expect(lienPlan(3, 'Series/NCIS')).toBe('/rangement?onglet=plan&emplacement=3&sous=Series%2FNCIS')
    expect(lienPlan(3, '')).toBe('/rangement?onglet=plan&emplacement=3')
  })
})
