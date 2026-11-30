/** Emplacements de l'explorateur, en cartes : nom, adresse, total, barre de part (écrite en %), état. */
import { clsx } from 'clsx'
import Barre from './Barre'
import type { CarteEmplacement } from './types'

export default function CartesEmplacements({ cartes, choisi, onChoisir }: {
  cartes: CarteEmplacement[]
  choisi: string | number | null
  onChoisir: (id: string | number) => void
}) {
  return (
    <ul className="space-y-2" aria-label="Emplacements">
      {cartes.map(c => {
        const { Icone } = c
        return (
          <li key={c.id}>
            <button type="button" onClick={() => onChoisir(c.id)} aria-pressed={choisi === c.id}
              className={clsx('w-full text-left rounded-lg border p-3 hover:bg-gray-50',
                choisi === c.id ? 'border-blue-500 ring-1 ring-blue-500' : 'border-gray-200',
                c.inactif && 'opacity-60')}>
              <div className="flex items-center gap-2 min-w-0">
                <Icone size={16} className="text-gray-500 shrink-0" />
                <span className="font-medium text-sm truncate">{c.libelle}</span>
                {c.inactif && <span className="text-[10px] px-1.5 py-0.5 rounded bg-gray-200 text-gray-600">désactivé</span>}
              </div>
              <p className="text-xs text-gray-400 font-mono truncate mt-0.5" title={c.adresse}>{c.adresse}</p>
              <p className="text-sm mt-1 tabular-nums">{c.valeur}</p>
              {c.pourcent !== null && <Barre pourcent={c.pourcent} libelle={c.libellePart} />}
              {c.etat && <p className="text-xs text-gray-500 mt-1">{c.etat}</p>}
            </button>
          </li>
        )
      })}
    </ul>
  )
}
