/**
 * Tests — liste de pièces collée (utils/pieces) : même nettoyage que le serveur.
 */
import { describe, expect, it } from 'vitest'
import { lignesPieces, MAX_PIECES_LISTE } from '../../utils/pieces'

describe('lignesPieces', () => {
  it('retire puces et numéros, réduit les blancs, écarte vides et doublons', () => {
    expect(lignesPieces("- Pièce d'identité \n1. Justificatif   de domicile\r\n2) Avis d'imposition\n• pièce d'identité\n\n   \n* Bulletins"))
      .toEqual(["Pièce d'identité", 'Justificatif de domicile', "Avis d'imposition", 'Bulletins'])
  })
  it('plafonne', () => {
    expect(lignesPieces(Array.from({ length: 50 }, (_, i) => `pièce ${i}`).join('\n'))).toHaveLength(MAX_PIECES_LISTE)
  })
  it('rien de lisible → vide', () => {
    expect(lignesPieces(' - \n3.\n')).toEqual([])
  })
})
