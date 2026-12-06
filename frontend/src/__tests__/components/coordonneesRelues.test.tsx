/**
 * Tests — 17 bis : « Vos coordonnées » et « Barème » sont RELUS au chargement des Paramètres.
 * Avant : le hook ne reprenait qu'une liste fermée de clés ; `profil_*` et `bareme_*` étaient enregistrés
 * mais l'écran restait vide après rechargement. Rendu réel du hook + de l'écran, API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

// Toute méthode d'API non prévue échoue (le hook avale ces échecs) ; seule la config est servie.
const { ecoute, CONFIG } = vi.hoisted(() => {
const ecoute = (surcharge: Record<string, unknown> = {}) =>
  new Proxy({}, { get: (_c, nom: string) => surcharge[nom] ?? (() => Promise.reject(new Error('non simulé'))) })

const CONFIG = {
  tika_url: { valeur: 'http://tika.test:9998', source: 'base' },
  ollama_url: { valeur: 'http://ollama.test:11434', source: 'base' },
  default_model: { valeur: 'llama3.1:latest', source: 'base' },
  profil_nom: { valeur: 'Camille Exemple', source: 'base' },
  profil_adresse: { valeur: '12 rue des Tests', source: 'base' },
  profil_code_postal: { valeur: '75000', source: 'base' },
  profil_ville: { valeur: 'Testville', source: 'base' },
  profil_telephone: { valeur: '0102030405', source: 'base' },
  profil_email: { valeur: 'camille@exemple.test', source: 'base' },
  bareme_smic_horaire: { valeur: '12,34', source: 'base' },
  bareme_minimum_garanti: { valeur: '4,56', source: 'base' },
  bareme_verifie_le: { valeur: '2026-12-01', source: 'base' },
}
return { ecoute, CONFIG }
})

vi.mock('../../api', () => ({
  foldersApi: ecoute(), statsApi: ecoute(), promptsApi: ecoute(), templatesApi: ecoute(), documentsApi: ecoute(),
  systemApi: ecoute({ getConfig: () => Promise.resolve(CONFIG) }),
  extractApiError: () => 'erreur',
}))
vi.mock('../../components/common/Toast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { useParametres, type ParametresNav } from '../../components/settings/useParametres'
import { configDepuisReponse } from '../../components/settings/configDepuisReponse'
import VosCoordonnees from '../../components/settings/VosCoordonnees'
import type { SystemConfig } from '../../api'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
beforeEach(() => { hote = document.createElement('div'); document.body.appendChild(hote); racine = createRoot(hote) })
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const nav = { secProps: () => ({ open: true, onToggle: () => {} }) } as unknown as ParametresNav

function Ecran() {
  const ctx = useParametres()
  return <VosCoordonnees ctx={ctx} nav={nav} />
}
const valeurs = () => Array.from(hote.querySelectorAll('input')).map(i => i.value)

describe('configDepuisReponse', () => {
  it('reprend les coordonnées et le barème', () => {
    const c = configDepuisReponse(CONFIG as unknown as SystemConfig)
    expect(c.profil_nom).toBe('Camille Exemple')
    expect(c.profil_code_postal).toBe('75000')
    expect(c.bareme_smic_horaire).toBe('12,34')
    expect(c.bareme_verifie_le).toBe('2026-12-01')
  })

  it('clés absentes de la réponse : chaînes vides, pas undefined', () => {
    const c = configDepuisReponse({ tika_url: { valeur: 'a' }, ollama_url: { valeur: 'b' }, default_model: { valeur: 'c' } } as unknown as SystemConfig)
    expect(c.profil_ville).toBe('')
    expect(c.bareme_minimum_garanti).toBe('')
  })
})

describe('écran « Vos coordonnées » après chargement', () => {
  it('affiche le nom et le SMIC horaire relus du serveur', async () => {
    await act(async () => { racine.render(<Ecran />) })
    await act(async () => { await Promise.resolve() })
    const v = valeurs()
    expect(v).toContain('Camille Exemple')
    expect(v).toContain('12 rue des Tests')
    expect(v).toContain('12,34')
    expect(v).toContain('2026-12-01')
  })
})
