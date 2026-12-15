/**
 * useThemeSaison — applique le thème des saisons du jour (plan thèmes des saisons, étapes 4 à 7).
 * Recalculé au montage, quand une préférence change, et toutes les 10 minutes (pour passer minuit sans
 * recharger la page). Renvoie l'identifiant du thème affiché, pour la frise et les particules.
 */
import { useEffect, useState } from 'react'
import { appliquerTheme, themeAffiche, useApparenceStore } from '../stores/apparenceStore'

export function useThemeSaison(): string {
  const mode = useApparenceStore(s => s.mode)
  const themeFixe = useApparenceStore(s => s.themeFixe)
  const plages = useApparenceStore(s => s.plages)
  const choixIa = useApparenceStore(s => s.choixIa)
  const [maintenant, setMaintenant] = useState(() => new Date())

  useEffect(() => {
    const t = window.setInterval(() => setMaintenant(new Date()), 10 * 60_000)
    return () => window.clearInterval(t)
  }, [])

  const theme = themeAffiche({ ...useApparenceStore.getState(), mode, themeFixe, plages }, choixIa, maintenant)
  useEffect(() => { appliquerTheme(theme) }, [theme])
  return theme
}
