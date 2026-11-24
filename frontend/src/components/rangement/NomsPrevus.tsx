/**
 * Rangement › Plan de classement — aperçu du futur nom des épisodes (24/11/2026, option A de Thomas).
 * Sous une proposition de la règle des séries : le nom que chaque épisode recevra de « Titres des
 * épisodes (Plex) » une fois rangé. APERÇU seulement : le lot range sous le nom actuel, le renommage
 * reste une seconde validation.
 */
import type { NomsPrevus as Prevus } from '../../api/inventaire'

const MAX = 50

/** Le résumé d'une liste de noms prévus. PURE. */
export function resumeNomsPrevus(prevus: Prevus): { titre: string; note: string } {
  const n = prevus.noms.length
  return {
    titre: `Nom après « Titres des épisodes » : ${n} fichier${n > 1 ? 's' : ''}`,
    note: prevus.par === 'plex'
      ? 'Avec les titres de Plex.'
      : 'Sans titre pour l\'instant : « Titres des épisodes (Plex) » les ajoute à cet aperçu, sans rien renommer.',
  }
}

export default function NomsPrevus({ prevus }: { prevus: Prevus }) {
  const { titre, note } = resumeNomsPrevus(prevus)
  return (
    <details className="mt-1 text-xs">
      <summary className="cursor-pointer text-gray-600">{titre}</summary>
      <p className="mt-1 text-gray-500">{note} Le lot range d'abord les fichiers sous leur nom actuel.</p>
      <ul className="mt-1 ml-3 space-y-0.5 max-h-60 overflow-auto">
        {prevus.noms.slice(0, MAX).map(([actuel, prevu]) => (
          <li key={actuel} className="font-mono truncate" title={`${actuel} → ${prevu}`}>
            <span className="text-gray-400">{actuel}</span> → <span className="text-green-700">{prevu}</span>
          </li>
        ))}
        {prevus.noms.length > MAX && <li className="text-gray-400">… et {prevus.noms.length - MAX} autre(s)</li>}
      </ul>
    </details>
  )
}
