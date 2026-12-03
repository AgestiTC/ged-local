/**
 * Tests — Wiki › Réception des docs (plan doc-applis vers BookStack, étape 2) : états de publication, lien
 * vers la page du wiki (sinon la GED pour un PDF), alerte à 90 jours. API simulée, données fictives.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

vi.unmock('react')

const api = vi.hoisted(() => ({ lister: vi.fn(), versions: vi.fn(), contenuVersion: vi.fn() }))
vi.mock('../../api/docApplications', () => ({ docApplicationsApi: api }))
vi.mock('../../api', () => ({ extractApiError: (e: unknown) => String(e) }))

import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { MemoryRouter } from 'react-router-dom'
import DocApplicationsPage from '../../pages/DocApplicationsPage'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let hote: HTMLDivElement
let racine: Root
const attendre = () => act(async () => { await new Promise(r => setTimeout(r, 0)) })

const doc = (extra: object) => ({ id: 'd1', nom: 'guide.md', titre: 'Guide du Composeur', version: '1.5.22',
  date_depot: '2026-12-01T10:00:00Z', nb_versions: 3, statut: 'indexed', ...extra })

beforeEach(() => {
  hote = document.createElement('div')
  document.body.appendChild(hote)
  racine = createRoot(hote)
  api.lister.mockReset()
})
afterEach(() => { act(() => racine.unmount()); hote.remove() })

const rendre = async () => {
  await act(async () => { racine.render(<MemoryRouter><DocApplicationsPage /></MemoryRouter>) })
  await attendre()
}

describe('Réception des docs — supervision', () => {
  it('publiée : pastille verte, « lire dans le wiki » mène à BookStack', async () => {
    api.lister.mockResolvedValue({ jours_sans_depot: 90, applications: [{
      appli: 'composeur-yealink', regle: 'Docs', dernier_depot: '2026-12-01T10:00:00Z', en_retard: false,
      publication: { statut: 'publie', code: null, message: null, depuis: '2026-12-01T10:15:00Z' },
      documents: [doc({ bookstack_url: 'https://wiki.agesti.fr/books/composeur/page/guide', publie_le: '2026-12-01T10:15:00Z' }),
        doc({ id: 'd2', nom: 'fiche.pdf', titre: 'Fiche', version: null, bookstack_url: null })],
    }] })
    await rendre()
    expect(hote.textContent).toContain('publiée dans le wiki')
    const wiki = [...hote.querySelectorAll('a')].find(a => a.textContent?.includes('lire dans le wiki')) as HTMLAnchorElement
    expect(wiki.getAttribute('href')).toBe('https://wiki.agesti.fr/books/composeur/page/guide')
    expect(wiki.getAttribute('target')).toBe('_blank')
    const ged = [...hote.querySelectorAll('a')].find(a => a.textContent?.includes('ouvrir')) as HTMLAnchorElement
    expect(ged.getAttribute('href')).toBe('/ged?doc=d2')     // le PDF reste dans la GED
    expect(hote.textContent).not.toContain('pas de dépôt depuis')
  })

  it('en attente : le motif est dit ; vieux dépôt : alerte à 90 jours', async () => {
    api.lister.mockResolvedValue({ jours_sans_depot: 90, applications: [{
      appli: 'composeur-yealink', regle: 'Docs', dernier_depot: '2026-06-01T10:00:00Z', en_retard: true,
      publication: { statut: 'en_attente', code: 'projet_inconnu', depuis: null,
        message: 'L’application « composeur-yealink » n’est pas déclarée dans la passerelle' },
      documents: [doc({ bookstack_url: null })],
    }] })
    await rendre()
    expect(hote.textContent).toContain('en attente : L’application « composeur-yealink » n’est pas déclarée')
    expect(hote.textContent).toContain('pas de dépôt depuis plus de 90 jours')
    expect(hote.textContent).not.toContain('lire dans le wiki')
  })

  it('jamais relevée : aucune pastille d’état', async () => {
    api.lister.mockResolvedValue({ jours_sans_depot: 90, applications: [{
      appli: 'autre', regle: 'Docs', dernier_depot: null, en_retard: true, publication: null, documents: [] }] })
    await rendre()
    expect(hote.textContent).not.toContain('publiée dans le wiki')
    expect(hote.textContent).not.toContain('en attente')
  })
})
