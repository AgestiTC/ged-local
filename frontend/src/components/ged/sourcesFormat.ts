// Intervalles proposés pour la synchro automatique. Défaut généreux (6 h) : un scan complet
// énumère des dizaines de milliers de fichiers sur le réseau — inutile de le faire toutes les 15 min.
export const INTERVALLES: { min: number; label: string }[] = [
  { min: 0, label: 'Désactivée' },
  { min: 60, label: 'Toutes les heures' },
  { min: 360, label: 'Toutes les 6 h' },
  { min: 1440, label: 'Une fois par jour' },
]

/** « il y a 3 h », « il y a 2 j » — plus lisible qu'une date absolue pour un « dernier passage ». */
export function depuis(iso?: string | null): string {
  if (!iso) return 'jamais'
  const min = Math.floor((Date.now() - new Date(iso).getTime()) / 60000)
  if (min < 1) return "à l'instant"
  if (min < 60) return `il y a ${min} min`
  if (min < 1440) return `il y a ${Math.floor(min / 60)} h`
  return `il y a ${Math.floor(min / 1440)} j`
}

