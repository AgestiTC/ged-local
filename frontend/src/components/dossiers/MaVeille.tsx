/**
 * Onglet « Ma veille » de la page Dossiers (plan-veille-thematique, étape 4 ; décision D7).
 *
 * Les articles de TOUTES les veilles que je suis, du plus récent au plus ancien, avec le nom de la veille et du
 * flux. Filtre par veille (gardé dans l'adresse : la notification y mène directement), « à lire seulement »,
 * « Marquer lu », « Tout marquer lu » (sur le filtre en cours), « Garder » (devient une ressource du dossier).
 * Le « lu » est le mien : les autres gardent le leur.
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, ExternalLink, Rss, Star } from 'lucide-react'
import clsx from 'clsx'
import { dossiersApi, extractApiError, type MaVeille as Donnees, type VeilleItem } from '../../api'
import { useToast } from '../common/Toast'

function date(iso: string | null): string {
  return iso ? new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }) : ''
}

export default function MaVeille({ veille, onVeille }: { veille: string; onVeille: (slug: string) => void }) {
  const toast = useToast()
  const [donnees, setDonnees] = useState<Donnees | null>(null)
  const [aLireSeulement, setALireSeulement] = useState(true)
  const [erreur, setErreur] = useState<string | null>(null)

  const charger = async () => {
    try {
      setDonnees(await dossiersApi.maVeille({ veille: veille || undefined, non_lus: aLireSeulement }))
      setErreur(null)
    } catch (e) {
      setErreur(extractApiError(e, 'Ma veille est indisponible.'))
    }
  }

  useEffect(() => { void charger() }, [veille, aLireSeulement]) // eslint-disable-line react-hooks/exhaustive-deps

  const marquer = async (it: VeilleItem, lu: boolean) => {
    try {
      await dossiersApi.markItemLu(it.id, lu)
      await charger()
    } catch (e) { toast.error(`Action impossible : ${extractApiError(e)}`) }
  }

  const toutLu = async () => {
    try {
      const r = await dossiersApi.maVeilleToutLu(veille || undefined)
      toast.success(r.marques ? `${r.marques} article${r.marques > 1 ? 's' : ''} marqué${r.marques > 1 ? 's' : ''} lu${r.marques > 1 ? 's' : ''}.` : 'Rien à marquer.')
      await charger()
    } catch (e) { toast.error(`Action impossible : ${extractApiError(e)}`) }
  }

  const garder = async (it: VeilleItem) => {
    try {
      const r = await dossiersApi.promouvoirItem(it.id)
      toast.success(r.deja_present ? 'Déjà dans les ressources du dossier.' : 'Gardé dans les ressources du dossier.')
      await charger()
    } catch (e) { toast.error(`Action impossible : ${extractApiError(e)}`) }
  }

  if (erreur) return <p className="text-sm text-gray-500 bg-white border border-gray-200 rounded-lg p-4">{erreur}</p>
  if (!donnees) return null

  if (donnees.veilles.length === 0) {
    return (
      <div className="text-sm text-gray-500 bg-white border border-gray-200 rounded-lg p-4">
        Vous ne suivez encore aucune veille. Ouvrez un dossier, puis, dans sa <strong>Veille RSS</strong>, cliquez
        sur <strong>« Suivre cette veille »</strong>.
      </div>
    )
  }

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <select value={veille} onChange={e => onVeille(e.target.value)} aria-label="Filtrer par veille"
          className="text-sm border border-gray-300 rounded-md bg-white px-2 py-1.5 max-w-full">
          <option value="">Toutes mes veilles</option>
          {donnees.veilles.map(v => (
            <option key={v.slug} value={v.slug}>{v.titre}{v.non_lus ? ` (${v.non_lus})` : ''}</option>
          ))}
        </select>
        <label className="inline-flex items-center gap-1.5 text-xs text-gray-600">
          <input type="checkbox" checked={aLireSeulement} onChange={e => setALireSeulement(e.target.checked)}
            className="rounded border-gray-300" />
          À lire seulement
        </label>
        <span className="text-xs text-orange-700" aria-live="polite">
          {donnees.non_lus} à lire
        </span>
        {donnees.non_lus > 0 && (
          <button type="button" onClick={toutLu} className="ml-auto text-xs text-gray-500 hover:text-gray-700">
            Tout marquer lu
          </button>
        )}
      </div>

      {donnees.items.length === 0 ? (
        <p className="text-sm text-gray-500 bg-white border border-gray-200 rounded-lg p-4">
          {aLireSeulement ? 'Rien à lire pour le moment.' : 'Aucun article pour le moment.'}
        </p>
      ) : (
        <ul className="bg-white border border-gray-200 rounded-lg divide-y divide-gray-100">
          {donnees.items.map(it => (
            <li key={it.id} className={clsx('p-3 space-y-1', it.lu && 'opacity-60')}>
              <div className="flex items-start gap-2">
                <Rss size={14} className="text-orange-500 mt-0.5 shrink-0" />
                <div className="min-w-0 flex-1">
                  {it.url ? (
                    <a href={it.url} target="_blank" rel="noopener noreferrer"
                      onClick={() => { if (!it.lu) void marquer(it, true) }}
                      className={clsx('text-sm break-words hover:underline', it.lu ? 'text-gray-600' : 'font-medium text-gray-900')}>
                      {it.titre} <ExternalLink size={11} className="inline text-gray-400" />
                    </a>
                  ) : (
                    <span className={clsx('text-sm break-words', !it.lu && 'font-medium')}>{it.titre}</span>
                  )}
                  <p className="text-[11px] text-gray-400">
                    {it.veille_slug && (
                      <Link to={`/dossiers/${it.veille_slug}`} className="hover:underline">{it.veille_titre}</Link>
                    )}
                    {it.source && <> · {it.source}</>}
                    {it.date_pub && <> · {date(it.date_pub)}</>}
                  </p>
                  {it.resume && <p className="text-xs text-gray-500 line-clamp-3">{it.resume}</p>}
                </div>
              </div>
              <div className="flex flex-wrap gap-3 pl-6">
                <button type="button" onClick={() => marquer(it, !it.lu)}
                  className="inline-flex items-center gap-1 text-xs text-gray-500 hover:text-gray-800">
                  <Check size={12} /> {it.lu ? 'Remettre à lire' : 'Marquer lu'}
                </button>
                <button type="button" onClick={() => garder(it)} title="En faire une ressource permanente du dossier"
                  className="inline-flex items-center gap-1 text-xs text-gray-500 hover:text-amber-700">
                  <Star size={12} /> Garder
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
