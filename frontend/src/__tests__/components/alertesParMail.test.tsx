/** Tests — « Me prévenir aussi par mail » dans Mes alertes. Rendu réel, API simulée, données fictives. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')
const api = vi.hoisted(() => ({ preferences: vi.fn(), enregistrerPreferences: vi.fn() }))
vi.mock('../../api', () => ({ notificationsApi: api }))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn() }) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import PreferencesNotificationsSection from '../../components/settings/PreferencesNotificationsSection'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const BASE = {
  alertes: [{ type: 'jalons_echeance', libelle: 'Échéances (fictif)', active: true }],
  seuil_disque_pct: 80, seuil_croissance_pct: 50, seuil_croissance_gio: 5, silence_debut: null, silence_fin: null,
  mail_heure: null, mail_erreur: null, mail_adresse: 'camille@exemple.test',
}
let hote: HTMLDivElement
let racine: Root
const caseMail = () => Array.from(hote.querySelectorAll('label'))
  .find(l => l.textContent?.includes('par mail'))!.querySelector('input') as HTMLInputElement

async function rendre(prefs: object) {
  api.preferences.mockResolvedValue(prefs)
  api.enregistrerPreferences.mockImplementation((p: object) => Promise.resolve({ ...prefs, ...p, alertes: BASE.alertes }))
  await act(async () => { racine.render(<PreferencesNotificationsSection />) })
}

beforeEach(() => {
  hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote)
  vi.clearAllMocks()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

describe('Mes alertes — par mail', () => {
  it("s'allume, montre l'adresse et n'envoie que l'heure au serveur", async () => {
    await rendre(BASE)
    expect(caseMail().checked).toBe(false)
    await act(async () => { caseMail().click() })
    expect(hote.textContent).toContain('camille@exemple.test')
    await act(async () => { Array.from(hote.querySelectorAll('button')).find(b => b.textContent?.includes('Enregistrer'))!.click() })
    const envoye = api.enregistrerPreferences.mock.calls[0][0]
    expect(envoye.mail_heure).toBe(8)
    expect(envoye).not.toHaveProperty('mail_adresse')
    expect(envoye).not.toHaveProperty('mail_erreur')
  })

  it('sans adresse confirmée : grisé, avec quoi faire', async () => {
    await rendre({ ...BASE, mail_adresse: null })
    expect(caseMail().disabled).toBe(true)
    expect(hote.textContent).toContain('Connexion par mail')
  })

  it("allumé puis adresse retirée : l'échec est dit et on peut éteindre", async () => {
    await rendre({ ...BASE, mail_heure: 7, mail_adresse: null, mail_erreur: 'mot de passe refusé.' })
    expect(hote.textContent).toContain('Dernier mail non envoyé : mot de passe refusé.')
    expect(caseMail().disabled).toBe(false)
  })
})
