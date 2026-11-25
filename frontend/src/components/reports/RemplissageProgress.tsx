/**
 * RemplissageProgress — « Remplir un modèle » dans le panneau Résultat (25/11/2026).
 *
 * Avant : le remplissage tournait sans aucun retour visuel (seul le bouton disait « Remplissage… »),
 * puis le .docx se téléchargeait tout seul — et si le navigateur bloquait ce téléchargement, il n'y
 * avait plus aucun moyen de le récupérer. Ici : l'attente (avec la vraie raison, via FileIA),
 * l'avancement, puis un lien de téléchargement qui reste affiché.
 */
import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, Download, Loader2, XCircle } from 'lucide-react'
import { generateApi, suivreJob, type JobInfo } from '../../api'
import FileIA from '../common/FileIA'

interface Props {
  jobId: string
  /** Appelé une fois, quand le .docx est prêt. */
  onTermine: (job: JobInfo) => void
  /** Appelé une fois, en cas d'échec ou d'annulation. */
  onEchec: (message: string) => void
}

export default function RemplissageProgress({ jobId, onTermine, onEchec }: Props) {
  const [job, setJob] = useState<JobInfo | null>(null)
  const [injoignable, setInjoignable] = useState(false)
  // Les rappels changent à chaque rendu du parent : on garde les derniers sans relancer le suivi.
  const rappels = useRef({ onTermine, onEchec })
  rappels.current = { onTermine, onEchec }

  useEffect(() => {
    let fini = false
    setJob(null); setInjoignable(false)
    suivreJob(jobId, j => { if (!fini) setJob(j) })
      .then(j => {
        if (fini) return
        setJob(j)
        if (j.statut === 'completed') rappels.current.onTermine(j)
        else rappels.current.onEchec(j.statut === 'cancelled'
          ? 'Remplissage annulé'
          : `Remplissage échoué : ${j.erreur ?? 'Ollama ?'}`)
      })
      .catch(() => {
        if (fini) return
        setInjoignable(true)
        rappels.current.onEchec('Suivi du remplissage impossible (serveur ?)')
      })
    return () => { fini = true }
  }, [jobId])

  if (injoignable) {
    return (
      <Ligne icone={<XCircle size={16} className="text-red-500" />}>
        Le serveur ne répond plus : le remplissage continue peut-être. Rouvrez la tâche depuis
        le widget « Tâches » pour la suivre.
      </Ligne>
    )
  }

  if (!job || job.statut === 'pending') {
    return (
      <div className="space-y-3">
        <Ligne icone={<Loader2 size={16} className="animate-spin text-blue-500" />}>
          En attente de l'IA…
        </Ligne>
        <FileIA jobId={jobId} />
      </div>
    )
  }

  if (job.statut === 'running') {
    const pct = Math.max(0, Math.min(100, Math.round(job.progress ?? 0)))
    return (
      <div className="space-y-2">
        <Ligne icone={<Loader2 size={16} className="animate-spin text-blue-500" />}>
          {job.progress_message || 'Remplissage du modèle…'}
        </Ligne>
        <div className="h-1.5 bg-gray-100 rounded-full overflow-hidden"
          role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <div className="h-full bg-blue-500 transition-all" style={{ width: `${pct}%` }} />
        </div>
        <p className="text-xs text-gray-400">{pct} %</p>
      </div>
    )
  }

  if (job.statut === 'completed') {
    const nom = typeof job.resultat?.filename === 'string' ? job.resultat.filename : 'document-rempli.docx'
    return (
      <div className="space-y-3">
        <Ligne icone={<CheckCircle2 size={16} className="text-green-600" />}>
          Modèle rempli : <strong className="font-medium">{nom}</strong>
        </Ligne>
        <a
          href={generateApi.fillTemplateDownloadUrl(jobId)}
          download={nom}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg bg-blue-600 text-white hover:bg-blue-700"
        >
          <Download size={14} /> Télécharger le .docx
        </a>
        <p className="text-xs text-gray-400">
          Relisez-le avant de l'envoyer : l'IA peut s'être trompée de champ ou avoir laissé un trou.
        </p>
      </div>
    )
  }

  return (
    <Ligne icone={<XCircle size={16} className="text-red-500" />}>
      {job.statut === 'cancelled' ? 'Remplissage annulé.' : `Remplissage échoué : ${job.erreur ?? 'Ollama ?'}`}
    </Ligne>
  )
}

function Ligne({ icone, children }: { icone: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-2 text-sm text-gray-700">
      <span className="mt-0.5 shrink-0">{icone}</span>
      <p>{children}</p>
    </div>
  )
}
