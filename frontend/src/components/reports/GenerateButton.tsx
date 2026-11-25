/**
 * GenerateButton — Bouton de lancement de génération
 * Standalone : lit le store et affiche l'état en temps réel.
 */
import { Play, Loader2 } from 'lucide-react'
import { clsx } from 'clsx'
import { useDocumentStore } from '../../stores/documentStore'
import { useReportStore } from '../../stores/reportStore'

interface Props {
  className?: string
}

export default function GenerateButton({ className }: Props) {
  const { selectedIds } = useDocumentStore()
  const { prompt, isGenerating, startGeneration, outputMode, courrier } = useReportStore()

  // En mode « Tuto wiki » et « Courrier / mail », les documents sont optionnels (rédaction sans source).
  const isWiki = outputMode === 'wiki'
  const isCourrier = outputMode === 'courrier'
  const docsOptionnels = isWiki || isCourrier
  const canGenerate = prompt.trim().length > 0 && !isGenerating && (docsOptionnels || selectedIds.size > 0)

  const nbDocs = selectedIds.size
  const avecDocs = nbDocs > 0 ? ` (${nbDocs} doc${nbDocs > 1 ? 's' : ''})` : ''
  const quoi = courrier.genre === 'mail' ? 'le mail' : 'le courrier'
  const label = isGenerating
    ? 'Génération en cours…'
    : !docsOptionnels && nbDocs === 0
    ? 'Sélectionnez des documents'
    : !prompt.trim()
    ? (isWiki ? 'Décrivez le tuto à rédiger' : isCourrier ? `Dites ce que ${quoi} doit dire` : 'Entrez une instruction')
    : isWiki
    ? `Rédiger le tuto${avecDocs}`
    : isCourrier
    ? `Rédiger ${quoi}${avecDocs}`
    : `Générer (${nbDocs} doc${nbDocs > 1 ? 's' : ''})`

  return (
    <button
      onClick={() => startGeneration([...selectedIds])}
      disabled={!canGenerate}
      className={clsx(
        'flex items-center justify-center gap-2 w-full py-3 rounded-lg font-semibold text-sm transition-all',
        canGenerate
          ? 'bg-blue-600 hover:bg-blue-700 active:bg-blue-800 text-white shadow-sm'
          : 'bg-gray-100 text-gray-400 cursor-not-allowed',
        className,
      )}
    >
      {isGenerating
        ? <Loader2 size={15} className="animate-spin" />
        : <Play size={15} fill={canGenerate ? 'white' : 'currentColor'} />}
      {label}
    </button>
  )
}
