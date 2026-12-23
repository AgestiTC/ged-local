/**
 * Nouveautés — les derniers torrents de lycostorrent par module (plan lycostorrent + SeedMover, étape 7b).
 * Lire = lire un CACHE de lycostorrent : pas de confirmation Internet. Envoyer un torrent au client torrent
 * télécharge depuis Internet : confirmation (D3) dans la modale d'envoi. Le lien reste côté serveur.
 * Aucune affiche : le navigateur ne charge rien d'Internet.
 */
import { useState } from 'react'
import { Link } from 'react-router-dom'
import clsx from 'clsx'
import { Loader2 } from 'lucide-react'
import { mediasApi, type GroupeNouveautes, type LectureNouveautes, type TorrentCatalogue } from '../../api/medias'
import { BadgePlex, BoiteErreur, EnvoiClient, NotePlex, useChargement, useEnvois, type Envois, type ResultatEnvoi } from './EnvoiClient'
import { ListeTorrents } from './TorrentsMedias'

const REGLAGE = '/settings?section=set-telechargements'
/** Clé stable d'un groupe : elle ne change pas quand la liste se relit ou se réordonne. */
const cleGroupe = (g: GroupeNouveautes) => `${g.media_type ?? ''}:${g.tmdb_id ?? g.titre}:${g.annee ?? ''}`

export default function Nouveautes({ envois }: { envois?: Envois } = {}) {
  const [module, setModule] = useState<string | null>(null)
  const modules = useChargement(() => mediasApi.modules().then(r => r.modules), [])
  const courant = module ?? modules.donnees?.[0]?.id ?? null
  const lecture = useChargement<LectureNouveautes | null>(() => (courant ? mediasApi.nouveautes(courant) : Promise.resolve(null)), [courant])
  const [ouvert, setOuvert] = useState<string | null>(null)
  const [aEnvoyer, setAEnvoyer] = useState<{ module: string; torrent: TorrentCatalogue } | null>(null)
  const local = useEnvois()
  const suivi = envois ?? local

  if (modules.nonRegle || lecture.nonRegle) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 p-6 text-sm text-gray-600 text-center">
        lycostorrent n'est pas encore réglé. <Link to={REGLAGE} className="text-blue-600 underline">Indiquer son adresse et sa clé d'API</Link>.
      </div>
    )
  }
  const envoyer = (clientId: string, categorie: string): Promise<ResultatEnvoi> => {
    if (!aEnvoyer) return Promise.resolve({ statut: 'ok' })
    const { module: m, torrent } = aEnvoyer
    return suivi.envoyer(`${m}:${torrent.guid}`,
      () => mediasApi.envoyerNouveaute({ module: m, guid: torrent.guid ?? '', client_id: clientId, ...(categorie ? { categorie } : {}) }),
      () => setAEnvoyer(null))
  }
  const groupes: GroupeNouveautes[] = lecture.donnees?.groupes ?? []

  return (
    <div className="flex flex-col gap-3">
      {modules.erreur && <BoiteErreur message={modules.erreur} onReessayer={modules.recharger} />}
      {modules.donnees && modules.donnees.length === 0 && <p className="text-sm text-gray-600">Aucun module de Nouveautés n'est activé dans lycostorrent.</p>}
      {modules.donnees && modules.donnees.length > 0 && (
        <div role="group" aria-label="Module" className="flex flex-wrap gap-2">
          {modules.donnees.map(m => (
            <button key={m.id} type="button" aria-pressed={m.id === courant} onClick={() => { setModule(m.id); setOuvert(null) }}
              className={clsx('px-3 py-1 text-sm rounded-full border', m.id === courant ? 'bg-indigo-50 border-indigo-200 text-indigo-800 font-medium' : 'border-gray-200 text-gray-600 hover:bg-gray-50')}>
              {m.label}</button>))}
        </div>)}
      {lecture.erreur && <BoiteErreur message={lecture.erreur} onReessayer={lecture.recharger} />}
      {lecture.enCours && !lecture.erreur && courant && <p role="status" className="flex items-center gap-2 text-sm text-gray-600"><Loader2 size={14} className="animate-spin" /> Lecture des nouveautés…</p>}
      {lecture.donnees && courant && (
        <section className="bg-white rounded-xl border border-gray-200 p-3 sm:p-4">
          <h2 className="text-sm font-semibold text-gray-800 mb-2">{groupes.length ? `${groupes.length} sortie${groupes.length > 1 ? 's' : ''}` : 'Aucune nouveauté'}</h2>
          <NotePlex plex={lecture.donnees.plex} />
          {lecture.donnees.trackers_en_erreur.length > 0 && <p className="text-xs text-amber-700 mb-2">
            Trackers en erreur chez lycostorrent : {lecture.donnees.trackers_en_erreur.join(', ')}.</p>}
          <ul className="grid gap-3 sm:grid-cols-2">
            {groupes.map(g => {
              const k = cleGroupe(g)
              return (
              <li key={k} className="border border-gray-100 rounded-lg p-2">
                <button type="button" aria-expanded={ouvert === k} onClick={() => setOuvert(ouvert === k ? null : k)}
                  className="w-full text-left">
                  <span className="block text-sm font-medium text-gray-800 break-words">{g.titre}{g.annee ? ` (${g.annee})` : ''}</span>
                  {g.artiste && <span className="block text-xs text-gray-500">{g.artiste}</span>}
                  <span className="block text-xs text-gray-500">{g.torrents.length} torrent{g.torrents.length > 1 ? 's' : ''} · jusqu'à {g.sources} source{g.sources > 1 ? 's' : ''}</span>
                  {g.deja_possede === true && <span className="inline-block mt-1"><BadgePlex type={g.possede_type} /></span>}
                </button>
                {ouvert === k && (
                  <div className="mt-2">
                    <ListeTorrents torrents={g.torrents} prefixe={courant} envoyes={suivi.envoyes} dernier={suivi.dernier}
                      onEnvoyer={t => setAEnvoyer({ module: courant, torrent: t })} />
                  </div>)}
              </li>)})}
          </ul>
        </section>)}
      {aEnvoyer && <EnvoiClient titre={aEnvoyer.torrent.titre} enCours={suivi.enCours} onFermer={() => setAEnvoyer(null)} onEnvoyer={envoyer} />}
    </div>
  )
}
