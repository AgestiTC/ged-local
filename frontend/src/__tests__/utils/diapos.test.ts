/**
 * Tests — brouillon d'édition des diapos (fonctions pures de utils/diapos).
 */
import { describe, expect, it } from 'vitest'
import {
  ajouterDiapo, brouillonDepuis, deplacerDiapo, diaposDepuisBrouillon, pointsDepuisTexte, supprimerDiapo,
} from '../../utils/diapos'

describe('points ↔ texte', () => {
  it('une ligne par point, puces et blancs retirés, lignes vides ignorées', () => {
    expect(pointsDepuisTexte(' - Un \n\n• Deux\r\n*  Trois\n   ')).toEqual(['Un', 'Deux', 'Trois'])
  })
  it('aller-retour API → brouillon → API', () => {
    const slides = [{ titre: 'A', points: ['x', 'y'], document_id: 'doc-1' }, { titre: 'B', points: [], document_id: null }]
    const brouillon = brouillonDepuis(slides)
    expect(brouillon).toEqual([{ titre: 'A', texte: 'x\ny', document_id: 'doc-1' }, { titre: 'B', texte: '', document_id: null }])
    expect(diaposDepuisBrouillon(brouillon)).toEqual(slides)
    expect(brouillonDepuis([{ titre: 'C', points: [] }])[0].document_id).toBeNull()   // diapo d'avant les images
  })
})

describe('ordre des diapos', () => {
  const l = ['a', 'b', 'c']
  it('monter / descendre échangent deux voisines, sans toucher la liste d\'origine', () => {
    expect(deplacerDiapo(l, 1, -1)).toEqual(['b', 'a', 'c'])
    expect(deplacerDiapo(l, 1, 1)).toEqual(['a', 'c', 'b'])
    expect(l).toEqual(['a', 'b', 'c'])
  })
  it('hors bornes : inchangée', () => {
    expect(deplacerDiapo(l, 0, -1)).toBe(l)
    expect(deplacerDiapo(l, 2, 1)).toBe(l)
    expect(deplacerDiapo(l, 7, 1)).toBe(l)
  })
  it('supprimer et ajouter', () => {
    expect(supprimerDiapo(l, 1)).toEqual(['a', 'c'])
    const b = brouillonDepuis([{ titre: 'A', points: [] }, { titre: 'B', points: [] }])
    expect(ajouterDiapo(b).map(d => d.titre)).toEqual(['A', 'B', ''])
    expect(ajouterDiapo(b, 0).map(d => d.titre)).toEqual(['A', '', 'B'])
  })
})
