/**
 * Partages & droits › « Voir l'arbre » — l'arborescence cible en grand, dans une fenêtre par-dessus la page floutée :
 * un ✕ pour fermer, un bouton « Générer le PDF » (demande de Thomas, 23/12/2026). Même arbre que le PDF du serveur
 * (`services/partages/arbre.py`) : les partages par domaine, dans l'ordre de la feuille de route, puis leurs dossiers de
 * premier niveau ; le validé et le « à décider » y sont, le refusé est compté mais hors de l'arbre. Rien ne se décide ici.
 */
import { useMemo } from 'react'
import { Download, Folder, FolderTree, HardDrive } from 'lucide-react'
import { clsx } from 'clsx'
import type { Domaine, PartageCible } from '../../../api/partages'
import Modale from '../../common/Modale'
import { BadgeStatut, DOMAINES, ICONE_DOMAINE, LIBELLE_ACTION, LIBELLE_DOMAINE, libelleReprise } from './commun'

export interface DomaineArbre { code: Domaine; libelle: string; partages: PartageCible[] }

/** Les partages non refusés par domaine, dans l'ordre de la feuille de route, et le nombre de lignes refusées (partages
 *  et dossiers) laissées hors de l'arbre. PURE. */
export function arbreParDomaine(partages: readonly PartageCible[]): { domaines: DomaineArbre[]; refuses: number } {
  const tries = [...partages].sort((a, b) => a.ordre - b.ordre || a.nom.localeCompare(b.nom))
  const refuses = tries.filter(p => p.statut === 'refusee').length
    + tries.filter(p => p.statut !== 'refusee').flatMap(p => p.dossiers).filter(d => d.statut === 'refusee').length
  const domaines = DOMAINES
    .map(code => ({ code, libelle: LIBELLE_DOMAINE[code], partages: tries.filter(p => p.domaine === code && p.statut !== 'refusee') }))
    .filter(d => d.partages.length > 0)
  return { domaines, refuses }
}

export default function ArbreCible({ partages, hote, occupe, onFermer, onPdf }: {
  partages: readonly PartageCible[]; hote: string; occupe: boolean; onFermer: () => void; onPdf: () => Promise<void>
}) {
  const { domaines, refuses } = useMemo(() => arbreParDomaine(partages), [partages])
  const total = domaines.reduce((s, d) => s + d.partages.length, 0)
  const branche = 'ml-1.5 border-l-2 pl-4'
  return (
    <Modale titre="Arborescence cible" etiquette="Arborescence cible" icone={<FolderTree size={18} className="text-blue-600" />}
      onFermer={onFermer} occupe={occupe} largeur="4xl" classeFond="bg-black/30 backdrop-blur-sm"
      actions={(
        <button type="button" onClick={() => void onPdf()} disabled={occupe || total === 0}
          className="flex items-center gap-1 text-sm px-3 py-1.5 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50">
          <Download size={14} /> {occupe ? 'PDF en cours…' : 'Générer le PDF'}</button>
      )}>
      <p className="text-xs text-gray-500 mb-3">
        {total} partage(s), tels que le plan du 13/11, les règles et l'IA locale les proposent : plein = validé, pointillé = à décider.
        Le PDF reprend cet arbre, et lui seul.
      </p>
      <div role="tree" aria-label="Arborescence cible" className="text-sm">
        <div className="flex items-center gap-2 font-mono font-semibold"><HardDrive size={16} className="text-gray-500" /> {'\\\\'}{hote}</div>
        <ul className={clsx(branche, 'border-gray-300 mt-2 space-y-4')}>
          {domaines.map(d => {
            const Icone = ICONE_DOMAINE[d.code] ?? Folder
            return (
              <li key={d.code} role="treeitem" aria-expanded="true">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                  <Icone size={14} /> {d.libelle} <span className="font-normal normal-case">· {d.partages.length}</span></div>
                <ul className={clsx(branche, 'border-gray-200 mt-1.5 space-y-2')}>
                  {d.partages.map(p => {
                    const dossiers = p.dossiers.filter(x => x.statut !== 'refusee')
                    return (
                      <li key={p.id} role="treeitem" aria-expanded={dossiers.length > 0 ? 'true' : undefined}>
                        <div className={clsx('flex flex-wrap items-center gap-2 rounded border px-2 py-1 w-fit',
                          p.statut === 'validee' ? 'border-green-600' : 'border-dashed border-blue-400')}>
                          <Folder size={14} className={p.statut === 'validee' ? 'text-green-600' : 'text-blue-500'} />
                          <span className="font-mono font-semibold">{p.nom}</span>
                          <BadgeStatut statut={p.statut} />
                          <span className="text-xs text-gray-500">{LIBELLE_ACTION[p.action] ?? p.action}
                            {p.reprend.length > 0 && <> · ← {p.reprend.map(libelleReprise).join(', ')}</>}</span>
                        </div>
                        {p.description && <p className="text-xs text-gray-600 mt-0.5 ml-1">{p.description}</p>}
                        {dossiers.length > 0 && (
                          <ul className={clsx(branche, 'border-gray-100 mt-1.5 space-y-1')}>
                            {dossiers.map(x => (
                              <li key={x.id} role="treeitem" className="flex flex-wrap items-center gap-2">
                                <Folder size={12} className="text-gray-400" />
                                <span className="font-mono text-xs">{x.nom}</span>
                                <BadgeStatut statut={x.statut} />
                                {x.reprend.length > 0 && <span className="text-xs text-gray-500">← {x.reprend.map(libelleReprise).join(', ')}</span>}
                              </li>
                            ))}
                          </ul>
                        )}
                      </li>
                    )
                  })}
                </ul>
              </li>
            )
          })}
        </ul>
      </div>
      {refuses > 0 && <p className="text-xs text-gray-500 mt-3">{refuses} ligne(s) refusée(s) : hors de l'arbre, et hors du PDF.</p>}
    </Modale>
  )
}
