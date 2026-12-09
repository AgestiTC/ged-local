/**
 * « Épisodes de podcast » — les épisodes gardés que la recherche GED a trouvés (plan GED-dossiers,
 * lot 2), avec le geste complet : **Diffuser** sur une enceinte de la maison, depuis la recherche.
 *
 * Même choix d'enceinte que la lecture d'un podcast dans son dossier (`DiffuserPodcast`) : la liste
 * vient de Home Assistant (réseau local), rien ne part tant qu'on n'a pas cliqué « Envoyer ».
 * L'audio ne transite jamais par Matothèque : c'est l'enceinte qui va le chercher.
 */
import { useState } from 'react'
import { Cast, ExternalLink, Headphones, Loader2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { extractApiError, maisonApi, type Enceinte, type EpisodeTrouve } from '../../api'
import { useToast } from '../common/Toast'
import { dureeLisible, lienDossier, urlHttp } from '../../utils/ressourcesGed'

function Diffuser({ ep }: { ep: EpisodeTrouve }) {
  const toast = useToast()
  const [enceintes, setEnceintes] = useState<Enceinte[] | null>(null)
  const [cible, setCible] = useState('')
  const [occupe, setOccupe] = useState(false)

  const ouvrir = async () => {
    setOccupe(true)
    try {
      const hp = await maisonApi.enceintes()
      setEnceintes(hp)
      setCible(hp.find(e => e.etat !== 'unavailable')?.entity_id ?? hp[0]?.entity_id ?? '')
      if (hp.length === 0) toast.info('Aucune enceinte : configure Home Assistant dans les Paramètres.')
    } catch (e) {
      toast.error(`Enceintes indisponibles : ${extractApiError(e)}`)
    } finally { setOccupe(false) }
  }

  const envoyer = async () => {
    if (!cible) { toast.error('Choisis une enceinte.'); return }
    setOccupe(true)
    try {
      await maisonApi.diffuser(cible, ep.audio_url, `${ep.emission} — ${ep.titre}`)
      toast.success('Envoyé sur l’enceinte.')
      setEnceintes(null)
    } catch (e) {
      toast.error(`Diffusion impossible : ${extractApiError(e)}`)
    } finally { setOccupe(false) }
  }

  if (enceintes === null) {
    return (
      <button type="button" onClick={ouvrir} disabled={occupe} aria-label={`Diffuser « ${ep.titre} » sur une enceinte`}
        className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-sky-200 text-sky-700 hover:bg-sky-50 disabled:opacity-50">
        {occupe ? <Loader2 size={12} className="animate-spin" /> : <Cast size={12} />} Diffuser
      </button>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5">
      <select aria-label="Enceinte" value={cible} onChange={e => setCible(e.target.value)}
        className="text-xs border border-gray-300 rounded-md px-1.5 py-1 max-w-[11rem]">
        {enceintes.map(e => (
          <option key={e.entity_id} value={e.entity_id} disabled={e.etat === 'unavailable'}>
            {e.nom}{e.etat === 'unavailable' ? ' (hors ligne)' : ''}
          </option>
        ))}
      </select>
      <button type="button" onClick={envoyer} disabled={occupe || !cible}
        className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-md bg-sky-600 text-white hover:bg-sky-700 disabled:opacity-50">
        {occupe ? <Loader2 size={12} className="animate-spin" /> : <Cast size={12} />} Envoyer
      </button>
      <button type="button" onClick={() => setEnceintes(null)} className="text-xs text-gray-400 hover:text-gray-600">Annuler</button>
    </span>
  )
}

// `compact` : une colonne, pour un panneau étroit (fiche d'un document, d'un jalon).
export default function EpisodesTrouves({ episodes, compact = false }: { episodes: EpisodeTrouve[]; compact?: boolean }) {
  if (episodes.length === 0) return null
  return (
    <section aria-label="Épisodes de podcast" className="mb-4">
      <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2 flex items-center gap-1.5">
        <Headphones size={13} className="text-sky-500" /> Épisodes de podcast ({episodes.length})
      </h2>
      <div className={compact ? 'grid gap-2 grid-cols-1' : 'grid gap-2 grid-cols-1 md:grid-cols-2 xl:grid-cols-3'}>
        {episodes.map(ep => (
          <div key={ep.id} className="border border-sky-200 bg-sky-50/40 rounded-lg p-3 space-y-1.5">
            <div className="flex items-center gap-1.5 text-[11px] text-sky-700">
              <Headphones size={12} />
              <Link to={lienDossier({ titre: ep.emission, dossier: ep.dossier })} className="hover:underline truncate"
                title={`Ouvrir « ${ep.emission} » dans le dossier « ${ep.dossier.titre} »`}>{ep.emission}</Link>
              {ep.pertinence != null && <span className="ml-auto text-gray-400">{ep.pertinence} %</span>}
            </div>
            <div className="text-sm font-medium text-gray-800">{ep.titre}</div>
            <div className="text-[11px] text-gray-500">
              {[ep.date_pub ? new Date(ep.date_pub).toLocaleDateString('fr-FR') : null, dureeLisible(ep.duree) || null]
                .filter(Boolean).join(' · ')}
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              <Diffuser ep={ep} />
              {urlHttp(ep.page_url) && (
                <a href={urlHttp(ep.page_url)} target="_blank" rel="noopener noreferrer" title="Page de l'épisode (site externe)"
                  aria-label={`Page de « ${ep.titre} » (site externe)`}
                  className="text-gray-500 hover:text-sky-700"><ExternalLink size={13} aria-hidden="true" /></a>
              )}
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
