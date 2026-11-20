/**
 * MarqueCorrection — « Corrigé à la main » sur un champ de la fiche IA (plan RAG, B7).
 *
 * Un champ corrigé par l'utilisateur n'est plus réécrit par l'IA (réanalyse, nouvelle version du
 * fichier, règle d'emplacement). « Rendre à l'IA » lève la protection : la valeur reste, la prochaine
 * analyse pourra la remplacer. Rien n'est affiché pour un champ que l'IA gère.
 */
import { useState } from 'react'
import { PenLine } from 'lucide-react'
import { documentsApi } from '../../api'
import type { ChampCorrigeable, MetadonneeIA } from '../../types'
import { useToast } from '../common/Toast'

interface Props {
  documentId: string
  meta: MetadonneeIA | null
  /** Champs couverts par cette marque (ex. catégorie + sous-catégorie). */
  champs: ChampCorrigeable[]
  onMeta: (meta: MetadonneeIA) => void
}

export default function MarqueCorrection({ documentId, meta, champs, onMeta }: Props) {
  const [envoi, setEnvoi] = useState(false)
  const toast = useToast()
  const corriges = champs.filter(c => meta?.corrige_main?.includes(c))
  if (corriges.length === 0) return null

  const rendre = async () => {
    setEnvoi(true)
    try {
      onMeta(await documentsApi.patchMetadata(documentId, { rendre_a_ia: corriges }))
      toast.success('Rendu à l\'IA : la prochaine analyse pourra le remplacer')
    } catch {
      toast.error('Impossible de rendre ce champ à l\'IA')
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <span className="inline-flex items-center gap-1.5 normal-case tracking-normal font-normal" data-testid="marque-correction">
      <span className="inline-flex items-center gap-1 text-[11px] px-1.5 py-0.5 rounded-full bg-amber-50 text-amber-700"
        title="Corrigé à la main : l'IA ne le remplace plus (nouvelle analyse, nouvelle version du fichier).">
        <PenLine size={10} /> corrigé à la main
      </span>
      <button type="button" onClick={rendre} disabled={envoi}
        title="L'IA pourra de nouveau le remplacer à la prochaine analyse (la valeur actuelle reste d'ici là)"
        className="text-[11px] text-gray-400 hover:text-blue-600 underline-offset-2 hover:underline disabled:opacity-40">
        Rendre à l'IA
      </button>
    </span>
  )
}
