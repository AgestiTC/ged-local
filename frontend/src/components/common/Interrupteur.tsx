/**
 * Interrupteur — bouton glissant oui/non (role="switch"), même rendu que celui des liens d'admin.
 * `occupe` : l'action est en cours (bouton désactivé, petit sablier à la place de la pastille).
 */
import { Loader2 } from 'lucide-react'

export default function Interrupteur({ actif, libelle, onChange, desactive = false, occupe = false }: {
  actif: boolean
  /** Ce que l'interrupteur affiche / masque : sert d'étiquette accessible. */
  libelle: string
  onChange: (actif: boolean) => void
  desactive?: boolean
  occupe?: boolean
}) {
  return (
    <button type="button" role="switch" aria-checked={actif} aria-label={libelle}
      disabled={desactive || occupe} onClick={() => onChange(!actif)}
      className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors disabled:opacity-60 ${actif ? 'bg-blue-600' : 'bg-gray-300'}`}>
      <span className={`inline-flex h-4 w-4 items-center justify-center transform rounded-full bg-white shadow transition-transform ${actif ? 'translate-x-4' : 'translate-x-0.5'}`}>
        {occupe && <Loader2 size={10} className="animate-spin text-gray-500" />}
      </span>
    </button>
  )
}
