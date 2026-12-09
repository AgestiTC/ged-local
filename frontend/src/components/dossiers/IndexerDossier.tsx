/**
 * Bouton « Indexer ce dossier » (plan GED-dossiers, lot 1) : rend les ressources du dossier et de
 * ses sous-dossiers cherchables PAR LE SENS depuis la GED. IA LOCALE seulement (modèle d'embedding) :
 * aucune sortie Internet, d'où l'absence de confirmation réseau. Par les mots, la GED les trouve déjà.
 */
import { useEffect, useRef, useState } from 'react'
import { Loader2, ScanSearch } from 'lucide-react'
import { dossiersApi, extractApiError, suivreJob } from '../../api'
import { useToast } from '../common/Toast'
import { libelleIndexation, type EtatIndexation } from '../../utils/ressourcesGed'

export default function IndexerDossier({ slug }: { slug: string }) {
  const toast = useToast()
  const [etat, setEtat] = useState<EtatIndexation | null>(null)
  const [avancement, setAvancement] = useState<string | null>(null)
  const monte = useRef(true)
  useEffect(() => { monte.current = true; return () => { monte.current = false } }, [])

  const [illisible, setIllisible] = useState(false)
  const charger = () => dossiersApi.indexation(slug)
    .then(e => { if (monte.current) { setEtat(e); setIllisible(false) } })
    .catch(() => { if (monte.current) setIllisible(true) })
  useEffect(() => { setEtat(null); charger() }, [slug])  // eslint-disable-line react-hooks/exhaustive-deps

  const lancer = async () => {
    setAvancement('En file d’attente…')
    try {
      const { job_id } = await dossiersApi.indexer(slug)
      const job = await suivreJob(job_id, j => {
        if (!monte.current) throw new Error('démonté')
        setAvancement(j.statut === 'pending' ? 'En file d’attente (IA en pause ou occupée ?)…' : (j.progress_message ?? 'Indexation…'))
      }, 1500)
      if (job.statut === 'completed') {
        const n = Number((job.resultat ?? {}).indexees ?? 0)
        toast.success(n > 0 ? `${n} ressource${n > 1 ? 's' : ''} indexée${n > 1 ? 's' : ''}.` : 'Tout était déjà à jour.')
      } else {
        toast.error(job.erreur ? `Indexation impossible : ${job.erreur}` : 'Indexation arrêtée.')
      }
    } catch (e) {
      if (monte.current) toast.error(extractApiError(e, 'Indexation impossible.'))
    } finally {
      if (monte.current) { setAvancement(null); charger() }
    }
  }

  const aJour = etat != null && etat.a_indexer === 0
  return (
    <span className="flex items-center gap-2" title={libelleIndexation(etat)}>
      <button type="button" onClick={lancer} disabled={avancement != null || aJour || etat?.total === 0}
        className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-md border border-violet-200 text-violet-700 hover:bg-violet-50 disabled:opacity-50">
        {avancement != null ? <Loader2 size={13} className="animate-spin" /> : <ScanSearch size={13} />}
        {aJour ? 'Dossier indexé' : 'Indexer ce dossier'}
      </button>
      <span role="status" className="text-[11px] text-gray-500">
        {avancement != null ? avancement
          : illisible ? 'État de l’index indisponible.'
          : etat && !aJour && etat.total > 0 ? `${etat.a_indexer} à indexer` : ''}
      </span>
    </span>
  )
}
