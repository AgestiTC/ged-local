/**
 * Rangement — renommages ouverts du plan (09/12/2026) : les titres d'épisodes par série, les noms parlants
 * des films par rubrique, jamais mélangés. Données fictives.
 */
import { describe, expect, it } from 'vitest'

import type { PlanProposition } from '../../api/inventaire'
import { cible, regrouperRenommages } from '../../components/rangement/renommages'

function prop(chemin: string, nouveau_nom: string | null, par: PlanProposition['par'], statut = 'proposee'): PlanProposition {
  return { chemin, nouveau_nom, par, statut, destination: chemin.split('/').slice(0, -1).join('/') } as PlanProposition
}

describe('renommages du plan', () => {
  it('sépare les épisodes (par série) des noms parlants (par rubrique)', () => {
    const { parSerie, parRubrique } = regrouperRenommages([
      prop('Series/Dark/S01/d1.mkv', 'Dark - S01E01.mkv', 'plex'),
      prop('Series/Dark/S01/d2.mkv', 'Dark - S01E02.mkv', 'regle'),
      prop('Films/Zootopie.2016.MULTi.mkv', 'Zootopie (2016).mkv', 'parlant'),
      prop('Films/Le.Grand.Voyage.2019.x264', 'Le Grand Voyage (2019)', 'parlant'),
      prop('Dessins Animes/Le.Roi.2001.VFF.avi', 'Le Roi (2001).avi', 'parlant'),
      prop('Films/Dune/Dune.Part.Two.2024.MULTi', 'Dune (2024)', 'parlant', 'validee'),   // déjà décidé
      prop('Telechargements/x', null, 'regle'),                                          // un déplacement
    ])
    expect(parSerie).toEqual([['Dark', 2]])
    expect(parRubrique).toEqual([['Dessins Animes', 1], ['Films', 2]])
  })

  it('met les noms de documents à part, par dossier', () => {
    const r = regrouperRenommages([
      prop('Tom/Papiers/SCAN_0001.pdf', '2026-11-12_EDF_facture.pdf', 'document'),
      prop('Tom/Papiers/scan2.pdf', 'b.pdf', 'document'),
      prop('SCAN_0009.pdf', 'c.pdf', 'document'),
      prop('Tom/Papiers/scan3.pdf', 'd.pdf', 'document', 'validee'),
      prop('Tom/Papiers/scan4.pdf', null, 'document', 'sans_place'),
    ])
    expect(r).toEqual({ parSerie: [], parRubrique: [], parDossier: [['', 1], ['Tom/Papiers', 2]] })
    expect(cible(prop('a/SCAN.pdf', 'x.pdf', 'document'))).toBe('Renommer en « x.pdf »')
  })

  it("annonce un nom parlant autrement qu'un titre d'épisode", () => {
    expect(cible(prop('Films/z.mkv', 'Zootopie (2016).mkv', 'parlant'))).toBe('Renommer en « Zootopie (2016).mkv »')
    expect(cible(prop('Series/Dark/S01/d1.mkv', 'Dark - S01E01.mkv', 'plex'))).toBe('Dark - S01E01.mkv (renommé sur place)')
    expect(cible(prop('Telechargements/x', null, 'regle'))).toBe('Telechargements')
  })
})
