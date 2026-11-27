/**
 * Puces de catégories de « Mes mails » (plan mails-tri-pj, M6).
 */
import { clsx } from 'clsx'
import { pucesCategories } from '../../utils/mails'

/** Puces de catégories (M6) : une par catégorie présente, avec son compteur ; cliquer filtre, recliquer
 *  retire. La case « Masquer les lettres d'info » les sort de la vue principale (leur puce reste). */
export default function PucesCategories({ compte, choisie, sansLettres, inactif, onChoisir, onSansLettres }: {
  compte: Record<string, number> | undefined; choisie: string; sansLettres: boolean; inactif: boolean
  onChoisir: (code: string) => void; onSansLettres: (oui: boolean) => void
}) {
  const puces = pucesCategories(compte)
  if (!puces.length) return null
  return (
    <div className={clsx('flex flex-wrap items-center gap-1.5', inactif && 'opacity-50 pointer-events-none')}>
      {puces.map(p => (
        <button key={p.code} type="button" onClick={() => onChoisir(p.code)} aria-pressed={choisie === p.code}
          className={clsx('text-xs px-2 py-0.5 rounded-full border transition-colors',
            choisie === p.code ? 'border-blue-400 bg-blue-50 text-blue-800'
              : p.code === 'lettres_info' && sansLettres ? 'border-dashed border-gray-300 text-gray-400 bg-white hover:bg-gray-50'
                : 'border-gray-200 text-gray-600 bg-white hover:bg-gray-50')}
          title={p.code === 'lettres_info' && sansLettres ? 'Masquées de la vue — cliquer pour les afficher' : undefined}>
          {p.label} <span className="text-gray-400">{p.n}</span>
        </button>
      ))}
      <label className="ml-auto flex items-center gap-1.5 text-xs text-gray-500 cursor-pointer select-none">
        <input type="checkbox" checked={sansLettres} onChange={e => onSansLettres(e.target.checked)} />
        Masquer les lettres d'info
      </label>
    </div>
  )
}
