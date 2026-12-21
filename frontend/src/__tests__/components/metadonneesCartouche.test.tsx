/** Rangement › Plan — cartouche « Métadonnées » (étape 3). Rendu réel, API simulée, données fictives. */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import MetadonneesCartouche, { dateLisible, totaux, valeurGroupe } from '../../components/rangement/MetadonneesCartouche'
import { infosApi, type EtatInfos, type GroupeInfos } from '../../api/infosFichiers'

vi.unmock('react')

const { toast, confirmerTexte } = vi.hoisted(() => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() }, confirmerTexte: vi.fn(),
}))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte }))
vi.mock('../../api/infosFichiers', () => ({
  infosApi: { lire: vi.fn(), groupes: vi.fn(), decider: vi.fn(), annuler: vi.fn(), lancerLecture: vi.fn() },
}))
const api = vi.mocked(infosApi)

const champ = (c = {}) => ({ posee: 0, proposee: 0, a_verifier: 0, refusee: 0, inconnue: 0, ...c })
const etat = (e: Partial<EtatInfos> = {}): EtatInfos => ({
  photos: { total: 412, a_lire: 30, avec_position: 41, date: champ({ posee: 310, proposee: 60, a_verifier: 4, inconnue: 38 }), evenement: champ({ proposee: 400, refusee: 12 }) },
  documents: { total: 38, a_lire: 0, avec_position: 0, date: champ({ proposee: 5, inconnue: 33 }), evenement: champ({ inconnue: 38 }) },
  lots: [], lecture: null, ...e,
})
const groupe = (g: Partial<GroupeInfos> = {}): GroupeInfos => ({
  dossier: '2019 Bretagne', source: 'nom', nb: 60, de: '2019-07-14', a: '2019-07-20', precision: 'jour', note: null, exemple: 'a.jpg', ...g,
})

let conteneur: HTMLDivElement
let racine: Root

async function rendre(dossier = '') {
  await act(async () => { racine.render(<MetadonneesCartouche emplacementId={3} dossier={dossier} />) })
}
/** Clique le bouton dont le texte ou l'étiquette est exactement `nom`. */
async function cliquer(nom: string) {
  const b = [...conteneur.querySelectorAll('button')].find(x => (x.getAttribute('aria-label') ?? x.textContent?.trim()) === nom)
  if (!b) throw new Error(`bouton absent : ${nom}`)
  await act(async () => { b.click() })
}

afterEach(() => { act(() => racine.unmount()); conteneur.remove() })

beforeEach(() => {
  vi.resetAllMocks()
  ;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  conteneur = document.body.appendChild(document.createElement('div'))
  racine = createRoot(conteneur)
  api.lire.mockResolvedValue(etat())
  api.groupes.mockResolvedValue({ total: 60, nb_groupes: 1, groupes: [groupe()] })
  api.decider.mockResolvedValue({ lot_id: 'x', nb: 65 })
})

describe('lecture des valeurs', () => {
  it('une date se montre à sa précision', () => {
    expect([dateLisible('2019-07-14', 'jour'), dateLisible('2019-07-01', 'mois'), dateLisible('2019-01-01', 'annee')])
      .toEqual(['14/07/2019', '07/2019', '2019'])
  })
  it('un groupe donne un intervalle, une date ou un nom', () => {
    expect(valeurGroupe('date', groupe())).toBe('du 14/07/2019 au 20/07/2019')
    expect(valeurGroupe('date', groupe({ de: '2019-01-01', a: '2019-01-01', precision: 'annee' }))).toBe('2019')
    expect(valeurGroupe('evenement', groupe({ de: 'Bretagne', a: 'Bretagne' }))).toBe('Bretagne')
  })
  it('les documents comptent pour la date, pas pour un évènement', () => {
    expect(totaux(etat(), 'date')).toEqual({ posee: 310, proposee: 65, a_verifier: 4, inconnue: 71 })
    expect(totaux(etat(), 'evenement')).toEqual({ posee: 0, proposee: 400, a_verifier: 0, inconnue: 12 })
  })
})

describe('cartouche', () => {
  it('valide tout le dossier affiché, après confirmation', async () => {
    await rendre('Photos')
    confirmerTexte.mockResolvedValueOnce(false)
    await cliquer('Valider les 65')
    expect(confirmerTexte).toHaveBeenCalledTimes(1)
    expect(api.decider).not.toHaveBeenCalled()
    confirmerTexte.mockResolvedValueOnce(true)
    await cliquer('Valider les 65')
    expect(api.decider).toHaveBeenCalledWith(3, 'Photos', { champ: 'date', etat: 'proposee', decision: 'posee' })
    expect(api.lire).toHaveBeenCalledTimes(2)
  })

  it('montre les dossiers et en décide un', async () => {
    api.groupes.mockResolvedValue({ total: 60, nb_groupes: 1, groupes: [groupe({ source: 'dossier', de: 'Bretagne', a: 'Bretagne' })] })
    await rendre()
    await cliquer('Voir les propositions : Évènement')
    expect(api.groupes).toHaveBeenCalledWith(3, '', 'evenement', 'proposee')
    expect(conteneur.textContent).toContain("d'après le nom du dossier")
    await cliquer('Refuser 2019 Bretagne')
    expect(api.decider).toHaveBeenCalledWith(3, '', {
      champ: 'evenement', etat: 'proposee', decision: 'refusee', groupe: { dossier: '2019 Bretagne', source: 'dossier', valeur: 'Bretagne' } })
  })

  it('dit pourquoi une date est à vérifier', async () => {
    api.groupes.mockResolvedValue({ total: 4, nb_groupes: 1, groupes: [groupe({ source: 'exif', note: "l'appareil dit 1980" })] })
    await rendre()
    await cliquer('À vérifier')
    expect(conteneur.textContent).toContain("l'appareil dit 1980")
  })

  it('annule le dernier lot et lance une lecture', async () => {
    api.lire.mockResolvedValue(etat({ lots: [{ id: 'l1', dossier: 'Photos', nb: 65, champ: 'date', vers: 'posee', cree_le: null }] }))
    api.annuler.mockResolvedValue({ statut: 'annule_partiel', remis: 60, gardes: 5 })
    api.lancerLecture.mockResolvedValue({ statut: 'demarre' })
    await rendre()
    await cliquer('Annuler')
    expect(toast.success).toHaveBeenCalledWith('Lot annulé : 60 valeur(s) remise(s). 5 changée(s) depuis, gardée(s).')
    await cliquer('Lire maintenant')
    expect(api.lancerLecture).toHaveBeenCalledWith(3, '')
  })

  it('ne montre rien pour un dossier sans photo ni document', async () => {
    api.lire.mockResolvedValue(etat({ photos: { ...etat().photos, total: 0 }, documents: { ...etat().documents, total: 0 } }))
    await rendre()
    expect(conteneur.textContent).toBe('')
  })

  it('dit une panne', async () => {
    api.lire.mockRejectedValue(new Error('x'))
    await rendre()
    expect(conteneur.querySelector('[role=alert]')).toBeTruthy()
  })
})
