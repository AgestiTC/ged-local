/**
 * gardeEnvoiIa — point de passage PARTAGÉ avant tout envoi interactif à l'IA (chat, rapport, comparatif…).
 * Depuis le 11/12/2026, GECO est traitée comme locale : plus aucun blocage côté écran. On rafraîchit
 * seulement l'affichage de la destination (sans attendre) ; le serveur reste la seule barrière.
 *
 * Usage :  const refus = await refusEnvoiIa()
 *          if (refus) { toast.error(refus); return }
 */
import { useIaDestinationStore } from '../stores/iaDestinationStore'

/** Envoi refusé par la garde (pour les chemins qui lèvent plutôt que de renvoyer un message). */
export class RefusEnvoiIa extends Error {
  constructor(message: string) { super(message); this.name = 'RefusEnvoiIa' }
}

/** Toujours null (on envoie) ; garde la signature pour les appelants. */
export async function refusEnvoiIa(): Promise<string | null> {
  void useIaDestinationStore.getState().chargerSiPerime()
  return null
}
