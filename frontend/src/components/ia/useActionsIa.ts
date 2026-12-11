/**
 * useActionsIa — LES deux gestes du bouton « IA LOCAL / IA GECO », partagés par l'en-tête, les
 * Paramètres et la proposition de repli du chat. Bascule directe dans les deux sens (plus de confirmation
 * depuis le 11/12/2026 : GECO est traitée comme locale).
 */
import { useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { useIaDestinationStore } from '../../stores/iaDestinationStore'
import { useAuthStore } from '../../stores/authStore'
import { estAdmin } from '../../utils/acces'
import { useToast } from '../common/Toast'

export function useActionsIa() {
  const toast = useToast()
  const navigate = useNavigate()

  /** Bascule vers GECO ; si elle est impossible, explique et renvoie vers les Paramètres. */
  const versGeco = useCallback(async (listeDisponible?: boolean) => {
    // Avant la 1re lecture, le store attend la lecture (au lieu de répondre « aucun modèle choisi »).
    const store = useIaDestinationStore.getState()
    const decision = await store.demanderBascule({ admin: estAdmin(useAuthStore.getState()), listeDisponible })
    if (decision.ok) {
      const r = await store.basculer('geco', { confirme: true, modele: useIaDestinationStore.getState().gecoModele })
      if (r.ok) toast.success(r.message)
      else toast.error(r.message)
      return
    }
    toast.error(decision.message)
    if (decision.raison === 'modele_manquant' || decision.raison === 'liste_indisponible') navigate('/settings')
  }, [toast, navigate])

  /** Retour immédiat sur IA locale, sans confirmation. */
  const versLocal = useCallback(async () => {
    const r = await useIaDestinationStore.getState().basculer('local')
    if (r.ok) toast.success(r.message)
    else toast.error(r.message)
  }, [toast])

  return { versGeco, versLocal }
}
