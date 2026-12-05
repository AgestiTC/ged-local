/** Fil d'Ariane de l'explorateur : chaque étape remonte à ce niveau ; la dernière est le dossier courant. */
import { ChevronRight } from 'lucide-react'
import type { EtapeFil } from './types'

export default function FilAriane({ fil, onAller }: { fil: EtapeFil[]; onAller: (chemin: string) => void }) {
  return (
    <nav aria-label="Fil d'Ariane" className="flex flex-wrap items-center gap-1 text-sm min-w-0">
      {fil.map((etape, i) => (
        <span key={`${i}-${etape.chemin}`} className="flex items-center gap-1 min-w-0">
          {i > 0 && <ChevronRight size={14} className="text-gray-400 shrink-0" />}
          {i < fil.length - 1
            ? <button type="button" onClick={() => onAller(etape.chemin)} className="text-blue-600 hover:underline truncate">{etape.libelle}</button>
            : <span tabIndex={-1} className="font-semibold truncate focus:outline-none" aria-current="page">{etape.libelle}</span>}
        </span>
      ))}
    </nav>
  )
}
