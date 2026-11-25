/**
 * Tests — mise en forme de la proposition de rangement d'un scan par l'IA (plan scans, phase 5.4).
 * Données fictives.
 */
import { describe, it, expect } from 'vitest'
import type { ScanItem, ScanPropositionIA } from '../../api'
import {
  cheminCourt, confirmable, consentementRequis, dateFr, enAttenteIA, memeAvis, pourcent, scansSurs, texteReconnaissance,
} from '../../utils/scanProposition'

const prop = (champs: Partial<ScanPropositionIA> = {}): ScanPropositionIA => ({
  reconnaissance: { type: 'Facture', emetteur: 'Énergie fictive', objet: 'électricité', date: '2026-11-12' },
  profil_id: 'p1', profil_nom: 'Facture', destination: 'smb://nas/Documents/Factures/2026/Énergie',
  destination_rejetee: null, nom: '2026-11-12_facture.pdf', nom_par: 'ia', tags: [], nouveau_profil: null,
  confiance: 0.86, raison: 'en-tête', par: 'local', modele: 'llama3.1:latest', cree_le: '2026-11-25T10:00:00Z',
  pour_utilisateur_id: null, mots_cles: null, accord_mots_cles: false, ...champs,
})

const item = (champs: Partial<ScanItem> = {}): ScanItem => ({
  id: 's1', statut: 'indexe', origine: 'boite', nb_pages: 1, erreur: null, reglages: {},
  created_at: null, range_at: null, profil_id: null, scanner_id: null,
  document: { id: 'd1', nom: 'scan.pdf', chemin: 'smb://nas/Scans/scan.pdf', statut: 'enriched', categorie: null, tags: [], resume: '' },
  proposition: null, ...champs,
})

describe('mise en forme', () => {
  it('raccourcit un chemin SMB sans l’hôte', () => {
    expect(cheminCourt('smb://nas/Documents/Factures/2026/')).toBe('Documents/Factures/2026')
    expect(cheminCourt('/docs/Factures')).toBe('/docs/Factures')
    expect(cheminCourt(null)).toBe('')
  })
  it('pourcentage et date', () => {
    expect(pourcent(0.856)).toBe('86 %')
    expect(pourcent(3)).toBe('100 %')
    expect(dateFr('2026-11-12')).toBe('12/11/2026')
    expect(dateFr('hier')).toBe('hier')
  })
  it('reconnaissance : champs vides omis', () => {
    expect(texteReconnaissance(prop())).toBe('Facture · Énergie fictive · 12/11/2026 · électricité')
    expect(texteReconnaissance(prop({ reconnaissance: { type: 'Courrier', emetteur: null, objet: null, date: null } }))).toBe('Courrier')
    expect(texteReconnaissance(null)).toBe('')
  })
})

describe('décisions d’affichage', () => {
  it('même avis = même profil ET même dossier', () => {
    expect(memeAvis(prop(), prop({ par: 'geco' }))).toBe(true)
    expect(memeAvis(prop(), prop({ destination: 'smb://nas/Autre' }))).toBe(false)
    expect(memeAvis(prop({ profil_id: null }), prop({ profil_id: null }))).toBe(false)
    expect(memeAvis(prop(), undefined)).toBe(false)
  })
  it('confirmable seulement avec profil et dossier', () => {
    expect(confirmable(prop())).toBe(true)
    expect(confirmable(prop({ profil_id: null }))).toBe(false)
    expect(confirmable(prop({ destination: null }))).toBe(false)
  })
  it('scans sûrs : indexés, marqués sûrs, confirmables', () => {
    const sur = item({ id: 'a', proposition_sure: true, proposition_ia: { local: prop() } })
    const pasSur = item({ id: 'b', proposition_sure: false, proposition_ia: { local: prop() } })
    const range = item({ id: 'c', statut: 'range', proposition_sure: true, proposition_ia: { local: prop() } })
    const sansProfil = item({ id: 'd', proposition_sure: true, proposition_ia: { local: prop({ profil_id: null }) } })
    expect(scansSurs([sur, pasSur, range, sansProfil]).map(i => i.id)).toEqual(['a'])
    const doublon = item({ id: 'e', proposition_sure: true, proposition_ia: { local: prop(),
      doublon: { document_id: 'x', nom: 'facture.pdf', chemin: 'smb://nas/F/x.pdf', similarite: 0.9 } } })
    expect(scansSurs([sur, doublon]).map(i => i.id)).toEqual(['a'])   // re-scan probable : jamais en groupe
  })
  it('attente de l’IA : indexé, avec document, sans proposition locale', () => {
    expect(enAttenteIA(item())).toBe(true)
    expect(enAttenteIA(item({ proposition_ia: { local: prop() } }))).toBe(false)
    expect(enAttenteIA(item({ document: null }))).toBe(false)
    expect(enAttenteIA(item({ statut: 'recu' }))).toBe(false)
  })
})

describe('consentement GECO', () => {
  it('reconnaît le 409 « consentement_requis » et rend l’avertissement', () => {
    const e = { response: { status: 409, data: { detail: { code: 'consentement_requis', message: 'Scan santé (fictif)' } } } }
    expect(consentementRequis(e)).toBe('Scan santé (fictif)')
  })
  it('ignore toute autre erreur', () => {
    expect(consentementRequis({ response: { status: 409, data: { detail: 'Ce scan est déjà rangé' } } })).toBeNull()
    expect(consentementRequis({ response: { status: 403, data: { detail: { code: 'consentement_requis' } } } })).toBeNull()
    expect(consentementRequis(new Error('réseau'))).toBeNull()
    expect(consentementRequis(null)).toBeNull()
  })
})

describe('suggestion de profil', () => {
  it('lien vers Paramètres › Scanners & profils, formulaire pré-rempli', async () => {
    const { lienNouveauProfil } = await import('../../utils/scanProposition')
    const lien = lienNouveauProfil({ nom: 'Impôts & taxes', destination: 'Documents/Administratif/{annee}' })
    const q = new URLSearchParams(lien.split('?')[1])
    expect(lien.startsWith('/settings?')).toBe(true)
    expect(q.get('section')).toBe('set-sources')
    expect(q.get('sous')).toBe('scanners')
    expect(q.get('nouveauProfil')).toBe('Impôts & taxes')
    expect(q.get('destination')).toBe('Documents/Administratif/{annee}')
    expect(new URLSearchParams(lienNouveauProfil({ nom: 'X', destination: null }).split('?')[1]).has('destination')).toBe(false)
  })
})
