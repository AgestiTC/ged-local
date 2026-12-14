/**
 * BarreRetour — première ligne d'un volet qui couvre l'écran sur téléphone : « ← Mes mails ».
 *
 * Les pages en deux volets (liste + détail) n'ont pas la place de les montrer côte à côte, ni l'un sous
 * l'autre : le détail passe en plein écran et cette barre ramène à la liste, restée à la même hauteur.
 * `className` dit à partir de quelle largeur elle disparaît (`md:hidden`, `lg:hidden`).
 */
import { ArrowLeft } from 'lucide-react'
import { clsx } from 'clsx'

export default function BarreRetour({ libelle, onRetour, className }: {
  libelle: string; onRetour: () => void; className?: string
}) {
  return (
    <button type="button" onClick={onRetour}
      className={clsx('shrink-0 w-full flex items-center gap-2 px-3 py-3 text-sm font-medium text-blue-700 bg-white border-b border-gray-200', className)}>
      <ArrowLeft size={16} /> {libelle}
    </button>
  )
}
