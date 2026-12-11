/**
 * Tests — point de passage avant envoi interactif : depuis le 11/12/2026 (GECO traitée comme locale),
 * il ne bloque JAMAIS ; il rafraîchit seulement l'affichage de la destination.
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'

const { iaDestination } = vi.hoisted(() => ({ iaDestination: vi.fn() }))
vi.mock('../../api', () => ({ systemApi: { iaDestination } }))

import { useIaDestinationStore, reinitialiserIaDestination } from '../../stores/iaDestinationStore'
import { useAuthStore } from '../../stores/authStore'
import { refusEnvoiIa } from '../../utils/gardeEnvoiIa'

beforeEach(() => {
  iaDestination.mockReset()
  useAuthStore.setState({ charge: true, authActive: false, utilisateur: null })
  reinitialiserIaDestination()
  useIaDestinationStore.setState({ destination: 'local', gecoModele: 'geco/x', connu: true, erreurLecture: false })
})

describe('refusEnvoiIa — rôle Utilisateur', () => {
  it('jamais bloqué, et aucun appel à la route de destination', async () => {
    useAuthStore.setState({ charge: true, authActive: true, utilisateur: { id: 'u', identifiant: 'm', nom: null, email: null, role: 'utilisateur' } })
    expect(await refusEnvoiIa()).toBeNull()
    expect(iaDestination).not.toHaveBeenCalled()
  })
})

describe('refusEnvoiIa — administrateur', () => {
  it('devenu GECO : on envoie quand même, et l\'affichage suit', async () => {
    iaDestination.mockResolvedValue({ destination: 'geco', geco_modele: 'geco/x' })
    expect(await refusEnvoiIa()).toBeNull()
    await vi.waitFor(() => expect(useIaDestinationStore.getState().destination).toBe('geco'))
  })
  it('relecture impossible : on envoie quand même (le serveur reste la barrière)', async () => {
    iaDestination.mockRejectedValue(new Error('réseau'))
    expect(await refusEnvoiIa()).toBeNull()
  })
})
