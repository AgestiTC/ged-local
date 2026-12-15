/**
 * useThemeSaison — applique le thème des saisons du jour (plan thèmes des saisons, étapes 4 à 7).
 * Recalculé au montage, quand une préférence change, et toutes les 10 minutes (pour passer minuit sans
 * recharger la page) ; les préférences et le choix de l'IA sont relus sur le serveur au même rythme. Renvoie l'identifiant du thème affiché, pour la frise et les particules.
 */
import { useEffect, useState } from 'react'
import { appliquerTheme, themeAffiche, useApparenceStore } from '../stores/apparenceStore'

export function useThemeSaison(): string {
  const mode = useApparenceStore(s => s.mode)
  const themeFixe = useApparenceStore(s => s.themeFixe)
  const plages = useApparenceStore(s => s.plages)
  const choixIa = useApparenceStore(s => s.choixIa)
  const [maintenant, setMaintenant] = useState(() => new Date())

  // Préférences de la personne et choix de l'IA : relus au démarrage puis à chaque recalcul (le choix de la
  // nuit arrive pendant que l'onglet reste ouvert).
  useEffect(() => { void useApparenceStore.getState().chargerServeur() }, [])
  useEffect(() => {
    const t = window.setInterval(() => { setMaintenant(new Date()); void useApparenceStore.getState().chargerServeur() }, 10 * 60_000)
    return () => window.clearInterval(t)
  }, [])

  const theme = themeAffiche({ ...useApparenceStore.getState(), mode, themeFixe, plages }, choixIa, maintenant)
  useEffect(() => { appliquerTheme(theme) }, [theme])
  return theme
}
