/**
 * « Lire les flux et indexer les épisodes » (plan GED-dossiers, lot 2) — action groupée sur un dossier.
 *
 * C'est une SORTIE INTERNET : rien ne part avant la fenêtre de confirmation commune
 * (`ConfirmationSortieInternet`), qui dit combien d'éditeurs seront contactés et ce qui sort (les
 * adresses des flux, rien d'autre). Les épisodes lus sont gardés ; leur indexation part ensuite en
 * file comme un LOT (Pause IA, nuit) — d'où le compte rendu en deux temps.
 */
import { useEffect, useRef, useState } from 'react'
import { Loader2, Rss } from 'lucide-react'
import { dossiersApi, extractApiError, suivreJob } from '../../api'
import { useToast } from '../common/Toast'
import { ConfirmationSortieInternet } from '../common/ConfirmationSortieInternet'
import { annonceLectureFlux, libelleEpisodes, type EtatEpisodes } from '../../utils/ressourcesGed'

export default function EpisodesDossier({ slug }: { slug: string }) {
  const toast = useToast()
  const [etat, setEtat] = useState<EtatEpisodes | null>(null)
  const [confirmer, setConfirmer] = useState(false)
  const [avancement, setAvancement] = useState<string | null>(null)
  const monte = useRef(true)
  useEffect(() => { monte.current = true; return () => { monte.current = false } }, [])

  const [illisible, setIllisible] = useState(false)
  const charger = () => dossiersApi.etatEpisodes(slug)
    .then(e => { if (monte.current) { setEtat(e); setIllisible(false) } })
    .catch(() => { if (monte.current) setIllisible(true) })
  useEffect(() => { setEtat(null); charger() }, [slug])  // eslint-disable-line react-hooks/exhaustive-deps

  const lancer = async () => {
    setConfirmer(false)
    setAvancement('Lecture des flux…')
    try {
      const { job_id, type } = await dossiersApi.lireEpisodes(slug)
      if (type !== 'dossier_episodes') {
        toast.info('L’indexation des épisodes de ce dossier est déjà en file.')
        return
      }
      const job = await suivreJob(job_id, j => {
        if (!monte.current) throw new Error('démonté')
        setAvancement(j.progress_message ?? 'Lecture des flux…')
      }, 1500)
      if (job.statut !== 'completed') {
        toast.error(job.erreur ? `Lecture impossible : ${job.erreur}` : 'Lecture arrêtée.')
        return
      }
      const r = (job.resultat ?? {}) as { lus?: number; nouveaux?: number; erreurs?: { titre: string }[]; sans_flux?: string[] }
      const erreurs = r.erreurs ?? []
      toast.success(`${r.lus ?? 0} flux lus, ${r.nouveaux ?? 0} nouvel${(r.nouveaux ?? 0) > 1 ? 's' : ''} épisode${(r.nouveaux ?? 0) > 1 ? 's' : ''}. ` +
        'L’indexation suit en file (elle attend la fin d’une Pause IA et la plage de nuit des lots).')
      if (erreurs.length) toast.error(`Flux illisible${erreurs.length > 1 ? 's' : ''} : ${erreurs.map(e => e.titre).join(', ')}`)
    } catch (e) {
      if (monte.current) toast.error(extractApiError(e, 'Lecture impossible.'))
    } finally {
      if (monte.current) { setAvancement(null); charger() }
    }
  }

  if (illisible && !etat) return <span role="status" className="text-[11px] text-gray-500">Épisodes : état indisponible.</span>
  if (!etat || etat.podcasts === 0) return null
  return (
    <>
      <span className="flex items-center gap-2" title={libelleEpisodes(etat)}>
        <button type="button" onClick={() => setConfirmer(true)} disabled={avancement != null || etat.avec_flux === 0}
          className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-md border border-sky-200 text-sky-700 hover:bg-sky-50 disabled:opacity-50">
          {avancement != null ? <Loader2 size={13} className="animate-spin" /> : <Rss size={13} />}
          Lire les flux et indexer les épisodes
        </button>
        <span role="status" className="text-[11px] text-gray-500">{avancement ?? libelleEpisodes(etat)}</span>
      </span>
      {etat.sans_flux.length > 0 && (
        <p className="w-full text-[11px] text-amber-700">
          {etat.sans_flux.length} podcast{etat.sans_flux.length > 1 ? 's' : ''} sans adresse de flux, donc sans épisodes
          dans la recherche : {etat.sans_flux.join(', ')}. Renseignez-la depuis le bouton « Diffuser » (l’enceinte) de chacun.
        </p>
      )}
      {confirmer && (
        <ConfirmationSortieInternet titre="Lire les flux des podcasts"
          message={<p>{annonceLectureFlux(etat)} Les épisodes lus sont gardés pour la recherche de la GED ;
            rien n’est relu ensuite sans un nouveau clic.</p>}
          onAnnuler={() => setConfirmer(false)} onConfirmer={lancer} />
      )}
    </>
  )
}
