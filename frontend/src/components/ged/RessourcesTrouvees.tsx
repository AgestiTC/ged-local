/**
 * « Dans vos dossiers » — les ressources des Dossiers que la recherche GED a trouvées à côté des
 * documents (plan GED-dossiers, lot 1). Une courte liste séparée, jamais mêlée aux fichiers : une
 * ressource n'est pas un fichier (pas d'aperçu, pas de téléchargement), elle mène à son dossier.
 */
import { ExternalLink, FolderOpen } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { RessourceTrouvee } from '../../api'
import { meta } from '../dossiers/typesRessource'
import { lienDossier, urlHttp } from '../../utils/ressourcesGed'

// `compact` : une colonne, pour un panneau étroit (fiche d'un document, d'un jalon).
export default function RessourcesTrouvees({ ressources, compact = false }: { ressources: RessourceTrouvee[]; compact?: boolean }) {
  if (ressources.length === 0) return null
  return (
    <section aria-label="Dans vos dossiers" className="mb-4">
      <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2 flex items-center gap-1.5">
        <FolderOpen size={13} className="text-violet-500" /> Dans vos dossiers ({ressources.length})
      </h2>
      <div className={compact ? 'grid gap-2 grid-cols-1' : 'grid gap-2 grid-cols-1 md:grid-cols-2 xl:grid-cols-3'}>
        {ressources.map(r => {
          const { label, Icon } = meta(r.type)
          return (
            <div key={r.id} className="relative border border-violet-200 bg-violet-50/40 rounded-lg p-3 hover:border-violet-400 transition-colors">
              <Link to={lienDossier(r)} className="block" title={`Ouvrir le dossier « ${r.dossier.titre} »`}>
                <div className="flex items-center gap-1.5 text-[11px] text-violet-700 mb-1">
                  <Icon size={13} /> {label}
                  {!r.active && <span className="ml-1 px-1.5 rounded bg-gray-200 text-gray-600">archivée</span>}
                  {r.pertinence != null && <span className="ml-auto text-gray-400">{r.pertinence} %</span>}
                </div>
                <div className="text-sm font-medium text-gray-800 pr-6">{r.titre}</div>
                {r.auteur && <div className="text-xs text-gray-500">{r.auteur}</div>}
                {r.note && <p className="text-xs text-gray-600 mt-1 line-clamp-2">{r.note}</p>}
                <div className="text-[11px] text-gray-400 mt-1.5">Dossier : {r.dossier.titre}</div>
              </Link>
              {urlHttp(r.url) && (
                <a href={urlHttp(r.url)} target="_blank" rel="noopener noreferrer" title="Ouvrir la source (site externe)"
                  aria-label={`Ouvrir la source de « ${r.titre} » (site externe)`}
                  className="absolute top-2.5 right-2.5 text-gray-500 hover:text-violet-700">
                  <ExternalLink size={14} aria-hidden="true" />
                </a>
              )}
            </div>
          )
        })}
      </div>
    </section>
  )
}
