import { describe, expect, it } from 'vitest'
import { agendasOuverts, type AgendaOuvrable } from '../../utils/agenda'

const a = (id: string, plus: Partial<AgendaOuvrable> = {}): AgendaOuvrable =>
  ({ id, type: 'caldav', libelle: id, actif: true, ecriture: false, ...plus })

describe('agendasOuverts — où poser un rendez-vous', () => {
  it("ne garde que les agendas CalDAV affichés et ouverts, l'agenda Matothèque en premier", () => {
    const liste = agendasOuverts([
      a('foyer', { inscriptible: true }),
      a('lecture-seule'),
      a('gmail', { type: 'ics', inscriptible: true }),
      a('masque', { inscriptible: true, actif: false }),
      a('perso', { ecriture: true }),
    ])
    expect(liste.map(s => s.id)).toEqual(['perso', 'foyer'])
  })

  it("rend une liste vide quand aucun agenda n'est ouvert", () => {
    expect(agendasOuverts([a('lecture-seule'), a('gmail', { type: 'ics' })])).toEqual([])
  })
})
