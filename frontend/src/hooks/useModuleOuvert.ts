/**
 * useModuleOuvert — ce module est-il ouvert à la personne connectée ? (plan menus par personne, étape 3)
 *
 * Pour masquer, dans une page, le bloc qui appelle un AUTRE module (liens de la fiche, « Tâche » depuis un
 * mail, publication au wiki…) : il répondrait 403 si ce module est fermé. Un admin a tout ; l'enfant perd
 * aussi les modules `adulte`. Confort seulement : le serveur reste la barrière.
 */
import { useAuthStore } from '../stores/authStore'
import { estAdmin, estEnfant } from '../utils/acces'
import { moduleOuvert } from '../components/layout/menuDefinition'

export function useModuleOuvert(id: string): boolean {
  return useAuthStore(s => estAdmin(s) || moduleOuvert(id, { enfant: estEnfant(s), modulesFermes: s.modulesFermes }))
}
