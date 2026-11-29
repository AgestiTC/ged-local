/**
 * Tests — « Mes boîtes » ouvert aux non-administrateurs (29/11/2026). Rendu réel, API simulée, données fictives.
 * Un utilisateur voit ses boîtes et peut en ajouter ; l'encart « Application Microsoft » (réglage système) n'est
 * montré qu'à un administrateur.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const mail = vi.hoisted(() => ({
  comptes: vi.fn(), fournisseurs: vi.fn(), demarrerMicrosoft: vi.fn(), connecter: vi.fn(), tester: vi.fn(),
  relever: vi.fn(), supprimer: vi.fn(), modifierCompte: vi.fn(),
}))
const systeme = vi.hoisted(() => ({ getConfig: vi.fn(), updateConfig: vi.fn() }))
const toast = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }))
vi.mock('../../api', () => ({ mailApi: mail, systemApi: systeme, extractApiError: (_e: unknown, d = 'Erreur') => d }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => toast }))
vi.mock('../../components/common/Confirmation', () => ({ confirmerTexte: vi.fn() }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import BoitesMail from '../../components/settings/BoitesMail'
import { useAuthStore } from '../../stores/authStore'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const COMPTE = {
  id: 'c1', fournisseur: 'imap', libelle: 'Perso', adresse: 'camille@exemple.test', imap_hote: 'imap.exemple.test',
  imap_port: 993, imap_chiffrement: 'ssl', imap_verifier_tls: true, identifiant: 'camille', secret_defini: true,
  smtp_hote: null, smtp_port: null, smtp_chiffrement: null, fenetre_jours: 7, etiquette_imap: false, resume: { smtp: false, inbox: 3, dossiers: 1 },
  auth: 'mot_de_passe', signature: '', verifie_le: null, derniere_releve: null, erreur: null,
}

let hote: HTMLDivElement
let racine: Root

function connecte(role: 'admin' | 'utilisateur') {
  useAuthStore.setState({
    authActive: true, suspensionJusqua: null,
    utilisateur: { id: 'u1', identifiant: 'camille', nom: 'Camille Durand', email: null, role },
  } as never)
}

async function rendre() {
  await act(async () => { racine.render(<BoitesMail />) })
}

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  Object.values(mail).forEach(f => f.mockReset())
  Object.values(systeme).forEach(f => f.mockReset())
  mail.comptes.mockResolvedValue([COMPTE])
  mail.fournisseurs.mockResolvedValue([])
  systeme.getConfig.mockResolvedValue({})
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('BoitesMail — ouvert aux non-administrateurs', () => {
  it('un utilisateur voit sa boîte, sans l’encart Application Microsoft ni lecture de la config système', async () => {
    connecte('utilisateur')
    await rendre()
    expect(hote.textContent).toContain('camille@exemple.test')
    expect(hote.textContent).not.toContain('Application Microsoft')
    expect(systeme.getConfig).not.toHaveBeenCalled()
  })

  it('un administrateur voit aussi l’encart Application Microsoft', async () => {
    connecte('admin')
    await rendre()
    expect(hote.textContent).toContain('Application Microsoft')
  })
})
