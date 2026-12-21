/** Rangement › Plan — cartouche « Métadonnées » (étapes 3 et 4). Rendu réel, API simulée, données fictives. */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import MetadonneesCartouche, { totaux, valeurGroupe } from '../../components/rangement/MetadonneesCartouche'
import { phraseCompte } from '../../components/rangement/RemplirEnMasse'
import { dateLisible, dateSaisie, etatLisible, liste, valeurLisible } from '../../components/rangement/infosTexte'
import { useAuthStore } from '../../stores/authStore'
import { infosApi, type EtatInfos, type GroupeInfos } from '../../api/infosFichiers'

vi.unmock('react')

const { toast, confirmerTexte } = vi.hoisted(() => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() }, confirmerTexte: vi.fn(),
}))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte }))
vi.mock('../../api/infosFichiers', () => ({
  infosApi: { lire: vi.fn(), groupes: vi.fn(), decider: vi.fn(), annuler: vi.fn(), lancerLecture: vi.fn(),
    apercuRemplissage: vi.fn(), remplir: vi.fn() },
}))
const api = vi.mocked(infosApi)

const champ = (c = {}) => ({ posee: 0, proposee: 0, a_verifier: 0, refusee: 0, inconnue: 0, ...c })
const etat = (e: Partial<EtatInfos> = {}): EtatInfos => ({
  photos: { total: 412, a_lire: 30, avec_position: 41, date: champ({ posee: 310, proposee: 60, a_verifier: 4, inconnue: 38 }), lieu: champ({ posee: 5, inconnue: 407 }), evenement: champ({ proposee: 400, refusee: 12 }) },
  documents: { total: 38, a_lire: 0, avec_position: 0, date: champ({ proposee: 5, inconnue: 33 }), lieu: champ({ posee: 1, inconnue: 37 }), evenement: champ({ inconnue: 38 }) },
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
  it('une date se saisit comme on l’écrit', () => {
    expect(['2019', '07/2019', '7/2019', '14/07/2019', '4.7.2019', ' 2019-07 ', '2019-07-14'].map(dateSaisie))
      .toEqual(['2019', '2019-07', '2019-07', '2019-07-14', '2019-07-04', '2019-07', '2019-07-14'])
    expect(['hier', '14/07', '19', '2019/07/14'].map(dateSaisie)).toEqual([null, null, null, null])
    expect(liste(' mer, vélo ;,')).toEqual(['mer', 'vélo'])
  })
  it('avant et après se lisent', () => {
    expect(valeurLisible('date', { valeur: '2019-07-01', precision: 'mois' })).toBe('07/2019')
    expect(valeurLisible('lieu', { valeur: 'Quiberon', pays: 'France' })).toBe('Quiberon (France)')
    expect([valeurLisible('tags', { valeur: ['a', 'b'] }), valeurLisible('tags', { valeur: [] }), valeurLisible('date', null)]).toEqual(['a, b', '—', '—'])
    expect([etatLisible({ valeur: 'x', etat: 'posee', source: 'main' }), etatLisible({ valeur: 'x', etat: 'posee', source: 'exif' }), etatLisible({ valeur: 'x', etat: 'a_verifier' })])
      .toEqual(['saisi à la main', '', 'à vérifier'])
    expect(phraseCompte({ vides: 3, gardees: 2 })).toBe('3 vide(s) rempli(s), 2 gardée(s)')
    expect(phraseCompte({})).toBe('rien à changer')
  })
  it('un document sans lieu ni évènement n’a rien d’inconnu', () => {
    expect(totaux(etat(), 'date')).toEqual({ posee: 310, proposee: 65, a_verifier: 4, inconnue: 71 })
    expect(totaux(etat(), 'lieu')).toEqual({ posee: 6, proposee: 0, a_verifier: 0, inconnue: 407 })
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

  it('un lieu se décide et se corrige commune par commune', async () => {
    const e = etat()
    api.lire.mockResolvedValue({ ...e, photos: { ...e.photos, lieu: { ...e.photos.lieu, proposee: 12 } } })
    api.groupes.mockResolvedValue({ total: 12, nb_groupes: 1, groupes: [groupe({ source: 'voisines', de: 'Quiberon', a: 'Quiberon', precision: null })] })
    await rendre()
    await cliquer('Voir les propositions : Lieu')
    expect(conteneur.textContent).toContain("d'après les photos prises dans les 2 heures")
    await cliquer('Valider 2019 Bretagne')
    expect(api.decider).toHaveBeenCalledWith(3, '', {
      champ: 'lieu', etat: 'proposee', decision: 'posee', groupe: { dossier: '2019 Bretagne', source: 'voisines', valeur: 'Quiberon' } })
    await cliquer('Corriger 2019 Bretagne')
    expect((conteneur.querySelector('[role=dialog] input[placeholder=Quiberon]') as HTMLInputElement).value).toBe('Quiberon')
  })

  it('dit pourquoi une date est à vérifier', async () => {
    api.groupes.mockResolvedValue({ total: 4, nb_groupes: 1, groupes: [groupe({ source: 'exif', note: "l'appareil dit 1980" })] })
    await rendre()
    await cliquer('À vérifier')
    expect(conteneur.textContent).toContain("l'appareil dit 1980")
  })

  it('annule le dernier lot et lance une lecture', async () => {
    api.lire.mockResolvedValue(etat({ lots: [{ id: 'l1', dossier: 'Photos', nb: 65, champs: ['date'], vers: 'posee', cree_le: null }] }))
    api.annuler.mockResolvedValue({ statut: 'annule_partiel', remis: 60, gardes: 5 })
    api.lancerLecture.mockResolvedValue({ statut: 'demarre' })
    await rendre()
    await cliquer('Annuler')
    expect(toast.success).toHaveBeenCalledWith('Lot annulé : 60 valeur(s) remise(s). 5 changée(s) depuis, gardée(s).')
    await cliquer('Lire maintenant')
    expect(api.lancerLecture).toHaveBeenCalledWith(3, '')
  })

  /** Écrit dans le champ dont l'étiquette commence par `nom`. */
  async function ecrire(nom: string, valeur: string) {
    const c = [...conteneur.querySelectorAll('label')].find(l => l.textContent?.startsWith(nom))?.querySelector('input')
    if (!c) throw new Error(`champ absent : ${nom}`)
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(c, valeur)
      c.dispatchEvent(new Event('input', { bubbles: true }))
    })
  }
  const cocher = (nom: string) => act(async () => { (conteneur.querySelector(`[aria-label="Remplir ${nom}"]`) as HTMLInputElement).click() })
  const apercu = (nb = 3) => ({
    fichiers: 412, changes: nb, champs: { date: { vides: nb, gardees: 409 } }, photos_non_lues: 2,
    lignes: ['a', 'b'].map(id => ({ id, nom: `${id}.jpg`, dossier: 'Photos', changements: {
      date: { avant: null, apres: { valeur: '2019-01-01', precision: 'annee' as const } } } })),
  })
  const demandee = { nature: 'tout', groupe: undefined, niveau: 'vides', saisies_aussi: false, date: '2019-07', lieu: '', pays: '',
    evenement: '', tags: ['mer', 'vélo'], personnes: [] }

  it('remplit en masse après un aperçu, sans les fichiers décochés', async () => {
    api.apercuRemplissage.mockResolvedValue(apercu())
    api.remplir.mockResolvedValue({ lot_id: 'l', nb: 2, fichiers: 2 })
    await rendre('Photos')
    await cliquer('Remplir en masse…')
    await ecrire('Date ou année', '07/2019')
    await ecrire('Étiquettes', 'mer, vélo')
    expect(conteneur.textContent).not.toMatch(/Remplir \d/)          // rien à écrire sans aperçu
    await cliquer("Voir l'aperçu")
    expect(api.apercuRemplissage).toHaveBeenCalledWith(3, 'Photos', demandee)
    expect(conteneur.textContent).toContain("2 photo(s) n'ont pas encore été lues")
    await cocher('a.jpg')
    await cliquer('Remplir 2 fichier(s)')
    expect(api.remplir).toHaveBeenCalledWith(3, 'Photos', { ...demandee, exclure: ['a'] })
    expect(toast.success).toHaveBeenCalledWith('2 fichier(s) rempli(s).')
    expect(conteneur.querySelector('[role=dialog]')).toBeNull()
  })

  it('« Tout décocher » ne garde que les fichiers cochés, et changer la saisie périme l’aperçu', async () => {
    api.apercuRemplissage.mockResolvedValue(apercu(900))
    api.remplir.mockResolvedValue({ lot_id: 'l', nb: 1, fichiers: 1 })
    await rendre()
    await cliquer('Remplir en masse…')
    await ecrire('Date ou année', '2019')
    await cliquer("Voir l'aperçu")
    await cliquer('Tout décocher')
    await cocher('a.jpg')
    await ecrire('Date ou année', '2020')
    expect(conteneur.querySelector('[aria-label="Aperçu"]')).toBeNull()
    await cliquer("Voir l'aperçu")
    await cliquer('Tout décocher')
    await cocher('b.jpg')
    await cliquer('Remplir 1 fichier(s)')
    expect(api.remplir.mock.calls[0][2]).toMatchObject({ date: '2020', seulement: ['b'] })
  })

  it('refuse une date illisible sans appeler le serveur, et garde la fenêtre ouverte sur une panne', async () => {
    await rendre()
    await cliquer('Remplir en masse…')
    await ecrire('Date ou année', 'hier')
    await cliquer("Voir l'aperçu")
    expect(api.apercuRemplissage).not.toHaveBeenCalled()
    expect(conteneur.querySelector('[role=dialog] [role=alert]')?.textContent).toContain('Date illisible')
    api.apercuRemplissage.mockRejectedValue(new Error('x'))
    await ecrire('Date ou année', '2019')
    await cliquer("Voir l'aperçu")
    expect(conteneur.querySelector('[role=dialog] [role=alert]')).toBeTruthy()
  })

  it('corrige une ligne de « Voir » : seulement ses fichiers', async () => {
    api.groupes.mockResolvedValue({ total: 4, nb_groupes: 1, groupes: [groupe({ source: 'exif', note: "l'appareil dit 1980" })] })
    api.apercuRemplissage.mockResolvedValue(apercu())
    await rendre()
    await cliquer('À vérifier')
    await cliquer('Corriger 2019 Bretagne')
    await ecrire('Date ou année', '2019')
    await cliquer("Voir l'aperçu")
    expect(api.apercuRemplissage.mock.calls[0][2]).toMatchObject({
      niveau: 'propositions', groupe: { champ: 'date', etat: 'a_verifier', dossier: '2019 Bretagne', source: 'exif' } })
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

describe('aide', () => {
  afterEach(() => act(() => { useAuthStore.setState({ wikiUrl: null }) }))
  it('« Comment ça marche ? » mène à la page du wiki, et disparaît sans wiki réglé', async () => {
    const lien = () => [...conteneur.querySelectorAll('a')].find(a => a.textContent === 'Comment ça marche ?')
    await rendre()
    expect(lien()).toBeUndefined()
    useAuthStore.setState({ wikiUrl: 'https://wiki.test/' })   // le store simulé ne prévient pas : nouveau rendu
    await rendre('2019')
    expect(decodeURIComponent(lien()!.href)).toBe('https://wiki.test/search?term="Retrouver ses photos par date et par lieu"')
  })
})
