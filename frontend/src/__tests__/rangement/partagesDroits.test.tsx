/**
 * Rangement › Partages & droits (étape 5) : les fonctions pures (écarts, matrice, personnes, lecteurs), puis l'écran monté
 * sur une API simulée — la matrice montre un É validé en plein et un É proposé en pointillé ; refuser une ligne la grise
 * sans la perdre ; les membres affichent « Tom — Thomas » quand Matothèque connaît la personne. Données fictives.
 */
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { CiblePartages, DroitCible, GroupeCible, LecteurCible, PartageCible, ReleveDonnees } from '../../api/partages'
import PartagesDroits, { messageProposition, resumeTache, VOLETS_CIBLE } from '../../components/rangement/partages/PartagesDroits'
import { calculerEcarts } from '../../components/rangement/partages/Ecarts'
import { nomFichier } from '../../components/rangement/partages/Sorties'
import { caseDe, classeCase, lignesMatrice } from '../../components/rangement/partages/MatriceDroits'
import { parPersonne } from '../../components/rangement/partages/Lecteurs'
import { reprisesDe } from '../../components/rangement/partages/Arborescence'
import { arbreParDomaine } from '../../components/rangement/partages/ArbreCible'
import { classeStatut, personneDe } from '../../components/rangement/partages/commun'

vi.unmock('react')
const { toast, partagesApi, netsightApi, utilisateurs, confirmerTexte } = vi.hoisted(() => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
  partagesApi: {
    lire: vi.fn(), gabarit: vi.fn(), proposer: vi.fn(), decider: vi.fn(), corriger: vi.fn(), validerTout: vi.fn(), remiseAZero: vi.fn(), releve: vi.fn(),
    sorties: vi.fn(), telecharger: vi.fn(),
    chemins: { arborescence: (f: string) => `/arborescence?format=${f}`, feuille: (f: string) => `/sorties/feuille-de-route?format=${f}`, reference: () => '/sorties/reference-netsight', lecteurs: (p: string) => `/sorties/lecteurs/${p}` },
  },
  netsightApi: { relever: vi.fn() },
  utilisateurs: vi.fn(),
  confirmerTexte: vi.fn(),
}))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte }))
vi.mock('../../api', () => ({ extractApiError: (e: Error) => e.message, authApi: { utilisateurs } }))
vi.mock('../../api/partages', () => ({ partagesApi }))
vi.mock('../../api/netsight', () => ({ netsightApi }))
vi.mock('../../stores/authStore', () => ({ useAuthStore: (sel: (s: { wikiUrl: string }) => unknown) => sel({ wikiUrl: 'https://wiki.fictif' }) }))

// ─── Jeu fictif ───────────────────────────────────────────────────────────────────────────────────────
const base = { raison: null, confiance: null, decide_par: null, decide_le: null, calcule_le: '2026-12-21T10:00:00+00:00' }
const partage = (id: number, nom: string, plus: Partial<PartageCible> = {}): PartageCible => ({
  ...base, id, nom, domaine: 'fam', description: null, proprietaire: null, action: 'renommer', reprend: [], dependances: null, ordre: id,
  dossiers: [], statut: 'proposee', par: 'gabarit', ...plus })
const groupe = (id: number, nom: string, membres: string[], plus: Partial<GroupeCible> = {}): GroupeCible => ({
  ...base, id, nom, genre: 'grp', description: null, membres, remplace: null, dans_acl: true, statut: 'proposee', par: 'gabarit', ...plus })
const droit = (id: number, p: PartageCible, g: GroupeCible | null, compte: string | null, d: DroitCible['droit'], statut: DroitCible['statut']): DroitCible => ({
  ...base, id, partage_id: p.id, partage: p.nom, groupe_id: g?.id ?? null, groupe: g?.nom ?? null, compte, droit: d, portee: null, statut, par: 'gabarit' })
const lecteur = (id: number, lettre: string, chemin: string | null, action: LecteurCible['action']): LecteurCible => ({
  ...base, id, personne: 'Tom', lettre, chemin, action, poste: null, statut: 'proposee', par: 'gabarit' })

const FAM = partage(1, 'fam-documents', { statut: 'validee', decide_par: 'tclement', reprend: [{ partage: 'Partage-Nas-Mato', dossier: null }],
  dossiers: [{ ...base, id: 100, partage_id: 1, nom: '[MaTo]', description: null, reprend: [{ partage: 'Partage-Nas-Mato', dossier: '[MaTo]' }], statut: 'proposee', par: 'gabarit' }] })
const DOCKER = partage(2, 'docker', { domaine: 'systeme', action: 'garder', reprend: [{ partage: 'docker', dossier: null }] })
const FAMILLE = groupe(10, 'grp-famille', ['Tom', 'MLB'], { statut: 'validee' })
const ADMINS = groupe(11, 'administrators', ['tclement'], { genre: 'systeme' })
const APP = groupe(12, 'app-photos', ['Tom', 'MLB'], { genre: 'app', dans_acl: false })
const D1 = droit(21, FAM, FAMILLE, null, 'E', 'validee')
const D2 = droit(22, DOCKER, ADMINS, null, 'E', 'proposee')
const D3 = droit(23, FAM, null, 'svc-ged', 'L', 'proposee')
const CIBLE: CiblePartages = {
  partages: [FAM, DOCKER], groupes: [FAMILLE, ADMINS, APP], droits: [D1, D2, D3],
  lecteurs: [lecteur(31, 'T:', '\\\\NAS-FICTIF\\fam-documents', 'garder'), lecteur(32, 'L:', null, 'retirer')],
  releve: { id: 'r1', source: 'netsight', releve_le: '2026-12-21T09:00:00+00:00', recu_le: '2026-12-21T09:05:00+00:00', hostname: 'NAS-FICTIF',
    site_nom: 'MATO', actif: true, raison: null, nb_comptes: 4, nb_groupes: 2, nb_partages: 3, nb_alertes: 1, empreinte: 'abc' },
  compte: { proposee: 8, validee: 3, refusee: 0 },
  proposition: { en_cours: null, derniere: null },
  netsight: { url: 'https://netsight.fictif/sites/1?onglet=nas', chemin: 'NAS › icône à côté de « NAS Synology » › Comptes et droits' },
}
const ace = (titulaire: string, nom: string, ecriture: boolean) => ({ titulaire, nom, effet: 'allow', lecture: true, ecriture })
const ACTUEL: ReleveDonnees = {
  hostname: 'NAS-FICTIF',
  comptes: [{ nom: 'Tom' }, { nom: 'MLB' }, { nom: 'tclement' }, { nom: 'netsight' }],
  groupes: [{ nom: 'administrators', membres: ['admin', 'tclement', 'netsight'] }, { nom: 'photo', membres: ['Tom', 'MLB'] }],
  shares: [
    { name: 'Partage-Nas-Mato', acl: [ace('user', 'Tom', true), ace('user', 'MLB', true)] },
    { name: 'docker', acl: [ace('everyone', 'everyone', false), ace('group', 'administrators', true)] },
    { name: 'Scan', acl: [] },
  ],
}

describe('fonctions pures', () => {
  it('écarts actuel → cible, compteur par volet', () => {
    const e = calculerEcarts(CIBLE, ACTUEL)
    expect(e.partages).toEqual({ aCreer: ['fam-documents'], sansCible: ['Scan'] })
    expect(e.groupes.aCreer).toEqual(['grp-famille', 'app-photos'])          // app-photos : hors ACL, mais à créer aussi
    expect(e.groupes.membres).toEqual([{ groupe: 'administrators', ajouter: [], retirer: ['admin', 'netsight'] }])
    // fam-documents vit encore dans Partage-Nas-Mato : grp-famille et svc-ged à ajouter, Tom et MLB à retirer ; docker : everyone à retirer
    expect(e.droits.aAjouter.map(x => `${x.partage}:${x.titulaire}`)).toEqual(['Partage-Nas-Mato:grp-famille', 'Partage-Nas-Mato:svc-ged'])
    expect(e.droits.aRetirer.map(x => `${x.partage}:${x.titulaire}:${x.type}`)).toEqual(['Partage-Nas-Mato:Tom:user', 'Partage-Nas-Mato:MLB:user', 'docker:everyone:everyone'])
    expect(e.lecteurs).toEqual({ monter: [], retirer: ['Tom L:'] })
    expect(e.total).toBe(2 + 2 + 1 + 2 + 3 + 1)
    // une ligne refusée ne compte plus ; sans relevé, seuls les lecteurs restent
    const sans = calculerEcarts({ ...CIBLE, droits: [D1, { ...D2, statut: 'refusee' }, D3] }, ACTUEL)
    expect(sans.droits.aRetirer.map(x => x.titulaire)).toEqual(['Tom', 'MLB', 'everyone', 'administrators'])
    expect(calculerEcarts(CIBLE, null).total).toBe(1)
  })
  it('matrice : lignes, cases, classes', () => {
    const lignes = lignesMatrice(CIBLE.groupes, CIBLE.droits)
    expect(lignes.map(l => l.libelle)).toEqual(['grp-famille', 'administrators', 'svc-ged'])   // app-photos hors matrice
    expect(caseDe(CIBLE.droits, FAM.id, lignes[0])?.id).toBe(21)
    expect(caseDe(CIBLE.droits, FAM.id, lignes[2])?.id).toBe(23)
    expect(caseDe(CIBLE.droits, DOCKER.id, lignes[0])).toBeUndefined()
    expect(classeCase(D1)).toContain('bg-green-600')                 // validé : plein
    expect(classeCase(D1)).toContain('border-solid')
    expect(classeCase(D2)).toContain('border-dashed')                 // proposé : pointillé
    expect(classeCase({ ...D2, statut: 'refusee' })).toContain('line-through')
    expect(classeStatut('refusee')).toContain('opacity-50')
  })
  it('personnes, lecteurs, reprises, messages', () => {
    const personnes = new Map([['Tom', 'Thomas'], ['MLB', 'MLB']])
    expect(personneDe('Tom', personnes)).toBe('Tom — Thomas')
    expect(personneDe('MLB', personnes)).toBe('MLB')
    expect(personneDe('svc-ged', personnes)).toBe('svc-ged')
    expect(parPersonne(CIBLE.lecteurs).map(([p, ls]) => [p, ls.map(l => l.lettre)])).toEqual([['Tom', ['L:', 'T:']]])
    expect(reprisesDe(CIBLE.partages, 'Partage-Nas-Mato').map(p => p.nom)).toEqual(['fam-documents'])
    expect(reprisesDe(CIBLE.partages, 'Scan')).toEqual([])
    // l'arbre de la fenêtre « Voir l'arbre » : par domaine, dans l'ordre de la feuille de route, le refusé compté à part
    const arbre = arbreParDomaine([DOCKER, FAM, { ...partage(3, 'pro-x', { domaine: 'pro', ordre: 0 }), statut: 'refusee' }])
    expect(arbre.domaines.map(d => [d.code, d.partages.map(p => p.nom)])).toEqual([['fam', ['fam-documents']], ['systeme', ['docker']]])
    expect(arbre.refuses).toBe(1)
    expect(messageProposition('demarre', true)).toContain("l'IA locale")
    expect(messageProposition('deja_en_file', false)).toContain('rien n\'est relancé')
    expect(resumeTache({ id: 'j', type: 'partages_proposer', statut: 'completed', progress: 100, message: null, ia: true, erreur: null, completed_at: null,
      resultat: { statut: 'partiel', regles: { droits: { ajoutes: 3, mis_a_jour: 0, intacts: 1, retires: 2 } }, ia: { bilan: {}, retenues: 4, rejets: [{ volet: 'droits', ligne: {}, raison: 'bob' }] }, message: 'Carte occupée' } }))
      .toBe('Dernière proposition (règles + IA locale, —) : partielle — règles : 3 ajoutée(s), 0 mise(s) à jour, 2 retirée(s) ; IA : 4 retenue(s), 1 rejetée(s). Carte occupée')
    expect(VOLETS_CIBLE.droits).toEqual(['groupes', 'droits'])
    expect(VOLETS_CIBLE.sorties).toEqual([])
    expect(nomFichier('feuille-de-route-nas-mato', 'md', new Date(2026, 11, 22, 9, 5))).toBe('feuille-de-route-nas-mato-20261222-0905.md')
  })
})

const SORTIES = {
  compte: { proposee: 8, validee: 3, refusee: 0 }, releve: true,
  feuille: { total: 3, phases: [
    { numero: 1, titre: 'Protéger : retirer everyone des ACL qui l\'ouvrent', gestes: [
      { phase: 1, type: 'retirer_everyone', titre: 'Retirer everyone de l\'ACL de docker', partage: 'docker', detail: '1 entrée(s) everyone, lecture. Pile par pile.', justification: 'la matrice validée de docker ne cite pas everyone', dependances: null, reversible: true }] },
    { numero: 4, titre: 'Créer les partages nouveaux', gestes: [
      { phase: 4, type: 'creer_partage', titre: 'Créer le partage pro-agesti', partage: 'pro-agesti', detail: 'Domaine pro.', justification: 'partages #3 (gabarit)', dependances: 'GED', reversible: false }] },
    { numero: 12, titre: 'Bilan', gestes: [{ phase: 12, type: 'bilan', titre: 'Relever NetSight et comparer', partage: null, detail: null, justification: null, dependances: null, reversible: true }] },
  ] },
  reference: { partages: 1, groupes: 3, comptes: 4 },
  lecteurs: [{ personne: 'Tom', monter: ['T:'], retirer: ['L:'], poste: null }],
}

describe('à l’écran', () => {
  let hote: HTMLDivElement
  let racine: Root
  beforeEach(() => {
    vi.resetAllMocks()
    ;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
    partagesApi.lire.mockResolvedValue(CIBLE)
    partagesApi.releve.mockResolvedValue(ACTUEL)
    utilisateurs.mockResolvedValue([{ identifiant: 'Tom', nom: 'Thomas' }, { identifiant: 'MLB', nom: null }])
    partagesApi.decider.mockResolvedValue({})
    confirmerTexte.mockResolvedValue(true)
    hote = document.body.appendChild(document.createElement('div'))
    racine = createRoot(hote)
  })
  afterEach(() => { act(() => racine.unmount()); hote.remove() })
  const monter = (adresse = '/rangement?onglet=partages') => act(async () => {
    racine.render(<MemoryRouter initialEntries={[adresse]}><PartagesDroits /></MemoryRouter>) })
  const bouton = (texte: string) => [...hote.querySelectorAll('button')].find(b => b.textContent?.includes(texte))!
  const onglet = (libelle: string) => [...hote.querySelectorAll<HTMLButtonElement>('[role=tab]')].find(b => b.textContent === libelle)!
  const caseMatrice = (label: string) => hote.querySelector<HTMLButtonElement>(`button[aria-label^="${label}"]`)!

  it('matrice : É validé plein, É proposé pointillé ; refuser grise sans perdre ; membres « Tom — Thomas »', async () => {
    await monter()
    expect(hote.textContent).toContain('Relevé NetSight : MATO (NAS-FICTIF)')
    expect(hote.textContent).toContain('1 alerte au diagnostic NetSight')
    await act(async () => onglet('Droits').click())
    const validee = caseMatrice('fam-documents × grp-famille')
    expect(validee.getAttribute('aria-label')).toBe('fam-documents × grp-famille : É, validee')
    expect(validee.className).toContain('bg-green-600')
    expect(validee.className).toContain('border-solid')
    const proposee = caseMatrice('docker × administrators')
    expect(proposee.className).toContain('border-dashed')
    expect(hote.textContent).toContain('Tout valider ce volet (4)')     // administrators, app-photos, docker × administrators, svc-ged
    // les membres : la personne Matothèque en face du compte DSM
    await act(async () => bouton('grp-famille').click())
    expect(hote.textContent).toContain('Tom — Thomas')
    expect(hote.textContent).toMatch(/MLB(?! —)/)
    // refuser la case proposée : l'appel part, et la case reste, barrée
    await act(async () => proposee.click())
    expect(hote.querySelector('[aria-label="Case choisie"]')?.textContent).toContain('docker')
    partagesApi.lire.mockResolvedValue({ ...CIBLE, droits: [D1, { ...D2, statut: 'refusee', decide_par: 'tclement' }, D3], compte: { proposee: 7, validee: 3, refusee: 1 } })
    await act(async () => bouton('Refuser').click())
    expect(partagesApi.decider).toHaveBeenCalledWith('droits', 22, 'refusee')
    const refusee = caseMatrice('docker × administrators')
    expect(refusee).toBeTruthy()
    expect(refusee.getAttribute('aria-label')).toContain('refusee')
    expect(refusee.className).toContain('line-through')
    expect(refusee.className).toContain('opacity-50')
    expect(hote.textContent).toContain('Refusées : 1')
  })

  it('Proposer lance la tâche ; Tout valider passe par chaque volet ; écarts, lecteurs, arborescence', async () => {
    partagesApi.proposer.mockResolvedValue({ job_id: 'j1', statut: 'demarre' })
    partagesApi.validerTout.mockResolvedValue({ ...CIBLE, validees: 1 })
    await monter('/rangement?onglet=partages&volet=ecarts')                   // lien direct : le volet s'ouvre
    expect(onglet('Écarts').getAttribute('aria-selected')).toBe('true')
    // le lien vers les conseils d'autorisations de NetSight (fiche du site, onglet NAS), nouvel onglet
    const conseils = hote.querySelector('a[href="https://netsight.fictif/sites/1?onglet=nas"]') as HTMLAnchorElement
    expect(conseils.textContent).toContain("Conseils d'autorisations des dossiers dans NetSight")
    expect(conseils.target).toBe('_blank')
    expect(conseils.title).toContain('Comptes et droits')
    await act(async () => bouton('Proposer (règles + IA locale)').click())
    expect(partagesApi.proposer).toHaveBeenCalledWith(true)
    expect(toast.success).toHaveBeenCalledWith(expect.stringContaining('Proposition lancée'))
    await act(async () => onglet('Droits').click())
    await act(async () => bouton('Tout valider ce volet').click())
    expect(confirmerTexte).toHaveBeenCalled()
    expect(partagesApi.validerTout.mock.calls.map(c => c[0])).toEqual(['groupes', 'droits'])
    await act(async () => onglet('Écarts').click())
    expect(hote.textContent).toContain('11 écarts')
    await act(async () => onglet('Lecteurs réseau').click())
    expect(hote.textContent).toContain('Tom — Thomas')
    expect(hote.textContent).toContain('plus de lecteur')
    await act(async () => onglet('Arborescence').click())
    expect(hote.textContent).toContain('Partage-Nas-Mato')                     // ce que fam-documents reprend
    // « Voir l'arbre » : la fenêtre par-dessus la page floutée, l'arbre par domaine, le PDF, le ✕
    partagesApi.telecharger.mockResolvedValue(undefined)
    await act(async () => bouton("Voir l'arbre").click())
    const fenetre = hote.querySelector<HTMLElement>('[role=dialog][aria-label="Arborescence cible"]')!
    expect(fenetre).toBeTruthy()
    expect(fenetre.parentElement?.className).toContain('backdrop-blur')
    const arbre = fenetre.querySelector('[role=tree]')!
    expect(arbre.textContent).toContain('\\\\NAS-FICTIF')
    expect(arbre.textContent).toContain('famille')
    expect(arbre.textContent).toContain('fam-documents')
    expect(arbre.textContent).toContain('[MaTo]')                             // le dossier de premier niveau
    expect(arbre.textContent).toContain('docker')
    await act(async () => bouton('Générer le PDF').click())
    expect(partagesApi.telecharger).toHaveBeenCalledWith('/arborescence?format=pdf', expect.stringMatching(/^arborescence-cible-nas-mato-\d{8}-\d{4}\.pdf$/), 'application/pdf')
    expect(toast.success).toHaveBeenCalledWith(expect.stringContaining('PDF de l\'arborescence'))
    await act(async () => fenetre.querySelector<HTMLButtonElement>('button[aria-label="Fermer"]')!.click())
    expect(hote.querySelector('[role=dialog]')).toBeNull()
    await act(async () => bouton('Actuel (3)').click())
    expect(hote.textContent).toContain('everyone')                            // l'ACL de docker, l'actuel
  })

  it('Sorties : phases de la feuille, lignes à décider signalées, téléchargements (.md, .json, .cmd par personne)', async () => {
    partagesApi.sorties.mockResolvedValue(SORTIES)
    partagesApi.telecharger.mockResolvedValue(undefined)
    await monter('/rangement?onglet=partages&volet=sorties')
    expect(partagesApi.sorties).toHaveBeenCalled()
    expect(hote.textContent).toContain('8 lignes encore à décider ne figurent pas ici')
    expect(hote.textContent).toContain('3 gestes, dans l\'ordre du plan NAS')
    expect(hote.textContent).toContain('Phase 1 — Protéger')
    expect(hote.textContent).toContain('Retirer everyone de l\'ACL de docker')            // la phase 1 est ouverte d'emblée
    expect(hote.textContent).not.toContain('Créer le partage pro-agesti')                 // la phase 4 est repliée
    await act(async () => bouton('Phase 4 — Créer les partages nouveaux').click())
    expect(hote.textContent).toContain('Créer le partage pro-agesti')
    expect(hote.textContent).toContain('Dépendances : GED')
    expect(hote.textContent).toContain('1 partage, 3 groupes, 4 comptes')
    expect(hote.textContent).toContain('Tom — Thomas')
    expect(hote.textContent).toContain('à (re)monter : T: · à retirer : L:')
    await act(async () => bouton('Télécharger .md').click())
    expect(partagesApi.telecharger).toHaveBeenCalledWith('/sorties/feuille-de-route?format=md', expect.stringMatching(/^feuille-de-route-nas-mato-\d{8}-\d{4}\.md$/), 'text/markdown')
    await act(async () => bouton('Télécharger .json').click())
    expect(partagesApi.telecharger).toHaveBeenCalledWith('/sorties/reference-netsight', expect.stringContaining('reference-netsight-nas-mato-'), 'application/json')
    await act(async () => bouton('Script net use (.cmd)').click())
    expect(partagesApi.telecharger).toHaveBeenCalledWith('/sorties/lecteurs/Tom', 'lecteurs-reseau-Tom.cmd', 'text/plain')
    expect(toast.success).toHaveBeenCalledWith(expect.stringContaining("Rien n'est exécuté"))
    // rien de validé : les boutons de la feuille et de la référence sont inactifs
    partagesApi.sorties.mockResolvedValue({ ...SORTIES, compte: { proposee: 11, validee: 0, refusee: 0 }, feuille: { total: 0, phases: [] }, lecteurs: [] })
    partagesApi.lire.mockResolvedValue({ ...CIBLE, compte: { proposee: 11, validee: 0, refusee: 0 } })
    await act(async () => hote.querySelector<HTMLButtonElement>('button[aria-label="Actualiser"]')!.click())
    expect(hote.textContent).toContain('Rien de validé pour l\'instant')
    expect(bouton('Télécharger .pdf').disabled).toBe(true)
    expect(hote.textContent).toContain('Aucun lecteur validé')
  })

  it('sans relevé : Proposer est désactivé, le gabarit se charge quand même', async () => {
    partagesApi.lire.mockResolvedValue({ ...CIBLE, partages: [], groupes: [], droits: [], lecteurs: [], releve: null, compte: { proposee: 0, validee: 0, refusee: 0 } })
    partagesApi.gabarit.mockResolvedValue({ ...CIBLE, bilan: { partages: { ajoutes: 2, mis_a_jour: 0, intacts: 0 } } })
    await monter()
    expect(hote.textContent).toContain('Aucun relevé NetSight')
    expect(bouton('Proposer (règles + IA locale)').disabled).toBe(true)
    expect(partagesApi.releve).not.toHaveBeenCalled()
    await act(async () => bouton('Charger le gabarit du 13/11').click())
    expect(partagesApi.gabarit).toHaveBeenCalled()
    expect(toast.success).toHaveBeenCalledWith(expect.stringContaining('2 proposition(s)'))
  })
})
