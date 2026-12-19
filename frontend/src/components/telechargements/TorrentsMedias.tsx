/**
 * Liste de torrents des Nouveautés et de Découvrir (lycostorrent, étape 7b) : même présentation que les résultats de recherche,
 * plus les badges de qualité. Aucun lien de téléchargement n'arrive ici : `guid` est un identifiant du serveur.
 */
import { ExternalLink, Send } from 'lucide-react'
import type { TorrentCatalogue } from '../../api/medias'
import { formatOctets } from '../../utils/format'
import { BadgePlex, MentionEnvoye, URL_WEB } from './EnvoiClient'

export function ListeTorrents({ torrents, prefixe, envoyes, dernier, onEnvoyer }:
  { torrents: TorrentCatalogue[]; prefixe: string; envoyes: Map<string, string>; dernier: string | null
    onEnvoyer: (t: TorrentCatalogue) => void }) {
  if (torrents.length === 0) return <p className="text-sm text-gray-500">Aucun torrent pour l'instant.</p>
  return (
    <ul>
      {torrents.map((t, i) => {
        const cle = `${prefixe}:${t.guid}`
        const client = t.guid ? envoyes.get(cle) : undefined
        return (
          <li key={`${t.guid ?? t.titre}-${i}`} className="py-2 border-b border-gray-100 last:border-0 flex flex-wrap items-start gap-x-3 gap-y-1">
            <div className="min-w-0 flex-1 basis-64">
              <div className="text-sm font-medium text-gray-800 break-words">{t.titre}</div>
              <div className="text-xs text-gray-500">{t.indexeur}{t.date && <> · {t.date}</>}</div>
              {t.badges.length > 0 && <div className="flex flex-wrap gap-1 mt-0.5">
                {t.badges.map(b => <span key={b} className="text-[10px] px-1 py-px rounded bg-gray-100 text-gray-600">{b}</span>)}</div>}
            </div>
            {t.deja_possede === true && <BadgePlex type={t.possede_type} />}
            <span className="text-xs text-gray-600 whitespace-nowrap">{formatOctets(t.taille)}</span>
            <span className="text-xs text-gray-600 whitespace-nowrap" title="Sources (seeders)">{t.sources} source{t.sources > 1 ? 's' : ''}</span>
            {t.info_url && URL_WEB.test(t.info_url) && <a href={t.info_url} target="_blank" rel="noopener noreferrer"
              className="flex items-center gap-1 text-xs text-blue-600 hover:underline"><ExternalLink size={12} /> Voir</a>}
            {client !== undefined
              ? <MentionEnvoye client={client} focaliser={cle === dernier} />
              : <button type="button" disabled={!t.guid} onClick={() => onEnvoyer(t)} aria-label={`Envoyer « ${t.titre} » à un client torrent`}
                  className="flex items-center gap-1 text-xs px-2 py-1 rounded-md border border-blue-200 text-blue-700 hover:bg-blue-50 disabled:opacity-40">
                  <Send size={12} /> Envoyer</button>}
          </li>)
      })}
    </ul>
  )
}
