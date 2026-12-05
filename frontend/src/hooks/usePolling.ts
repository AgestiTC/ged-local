/**
 * usePolling — relève périodique qui se tait (plan cohérence-structure, étape 17).
 *
 * Remplace les `setInterval` nus : un onglet caché ne sonde plus rien (reprise IMMÉDIATE au retour),
 * l'intervalle s'allonge quand rien ne tourne (`actif` faux → `intervalleAuRepos`, défaut 4 × intervalle),
 * et jamais deux exécutions de `fn` en même temps (la suivante est planifiée une fois la précédente finie,
 * donc une `fn` lente ne s'empile pas). Une `fn` qui échoue ne tue pas la boucle.
 *
 * `fn` peut changer à chaque rendu : on appelle toujours la dernière version, sans relancer la boucle.
 */
import { useEffect, useRef } from 'react'

export interface OptionsPolling {
  /** Délai (ms) entre deux relevés quand quelque chose tourne. */
  intervalle: number
  /** Délai (ms) quand `actif` est faux. Défaut : 4 × `intervalle`. */
  intervalleAuRepos?: number
  /** Vrai (défaut) = quelque chose tourne, rythme normal ; faux = rythme au repos. */
  actif?: boolean
  /** Vrai = aucun relevé du tout (rien à suivre). Faux (défaut) : la boucle tourne. */
  desactive?: boolean
  /** Faux = pas d'appel au montage : le premier relevé a lieu à l'échéance. Défaut : vrai. */
  immediat?: boolean
  /** Quand cette valeur change, un relevé a lieu aussitôt (ex. une tâche vient d'être créée). */
  reveil?: unknown
}

export const FACTEUR_REPOS = 4

export function usePolling(fn: () => unknown, options: OptionsPolling): void {
  const { intervalle, intervalleAuRepos, actif = true, desactive = false, immediat = true, reveil } = options
  const delai = actif ? intervalle : (intervalleAuRepos ?? intervalle * FACTEUR_REPOS)

  const derniere = useRef(fn)
  derniere.current = fn
  // Partagé entre les relances de la boucle (changement de rythme) : jamais deux `fn` à la fois.
  const enCours = useRef(false)
  // Délai de la boucle précédente : un simple changement de rythme replanifie sans rappeler tout de suite.
  const delaiPrecedent = useRef<number | null>(null)

  // Réveil : un changement de `reveil` (hors montage) déclenche un relevé immédiat.
  const reveilPrecedent = useRef(reveil)
  const relancer = useRef<() => void>(() => {})
  useEffect(() => {
    if (Object.is(reveilPrecedent.current, reveil)) return
    reveilPrecedent.current = reveil
    relancer.current()
  }, [reveil])

  useEffect(() => {
    if (desactive) { delaiPrecedent.current = null; return }
    let arrete = false
    let minuterie: ReturnType<typeof setTimeout> | undefined

    const planifier = () => {
      clearTimeout(minuterie)
      if (arrete || document.hidden) return
      minuterie = setTimeout(() => { void executer() }, delai)
    }
    const executer = async () => {
      if (arrete || document.hidden || enCours.current) return
      enCours.current = true
      try { await derniere.current() } catch { /* silencieux : on réessaie au prochain tick */ }
      finally { enCours.current = false; planifier() }
    }
    const auChangementDeVisibilite = () => {
      if (document.hidden) { clearTimeout(minuterie); return }
      clearTimeout(minuterie)
      if (enCours.current) return   // l'appel en vol replanifiera à sa fin
      void executer()
    }

    relancer.current = () => { clearTimeout(minuterie); if (!enCours.current) void executer() }
    document.addEventListener('visibilitychange', auChangementDeVisibilite)
    const changementDeRythme = delaiPrecedent.current !== null && delaiPrecedent.current !== delai
    delaiPrecedent.current = delai
    if (changementDeRythme || enCours.current || !immediat) planifier(); else void executer()
    return () => {
      arrete = true
      relancer.current = () => {}
      clearTimeout(minuterie)
      document.removeEventListener('visibilitychange', auChangementDeVisibilite)
    }
  }, [delai, desactive]) // `immediat` ne compte qu'au montage de la boucle
}
