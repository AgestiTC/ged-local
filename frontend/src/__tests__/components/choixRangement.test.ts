/**
 * Tests — Rangement : choisir ce qu'on range (demande de Thomas, 14/11/2026).
 * Un dossier limite la liste, le calcul et le lot ; seules les lignes cochées de l'aperçu entrent dans le lot.
 */
import { describe, it, expect } from 'vitest'
import { dansLeDossier, dossiersProposables, normaliserDossier, selectionLot } from '../../components/rangement/choixRangement'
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
