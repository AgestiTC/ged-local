/**
 * Tableau de l'explorateur : un niveau de dossier, trié par poids, avec la barre de part ÉCRITE en % et les
 * colonnes propres à l'écran. Un dossier se descend d'un clic ; un fichier s'ouvre si l'écran le permet.
 * En sélection multiple, une case par ligne et une case d'en-tête (à moitié cochée si une partie seulement).
 */
import { useEffect, useMemo, useRef, type ReactNode } from 'react'
import { FileText, Folder } from 'lucide-react'
import { clsx } from 'clsx'
import { nombre } from '../../utils/formatInventaire'
import Barre from './Barre'
import type { Colonne, LigneDossier, ModeSelection, Selection } from './types'

/** Tri par poids décroissant, STABLE (à poids égal, l'ordre reçu est gardé) ; dossiers d'abord sur demande. PURE. */
export function trierParPoids<L extends LigneDossier>(lignes: readonly L[], dossiersDabord = false): L[] {
  return lignes
    .map((l, i) => ({ l, i }))
    .sort((a, b) => (dossiersDabord ? Number(b.l.est_dossier) - Number(a.l.est_dossier) : 0)
      || b.l.poids - a.l.poids || a.i - b.i)
    .map(x => x.l)
}

/** État de la case d'en-tête : rien, tout, ou une partie des lignes cochables. PURE. */
export function etatEnTete(chemins: readonly string[], choisis: ReadonlySet<string>): 'aucun' | 'partiel' | 'tous' {
  const n = chemins.filter(c => choisis.has(c)).length
  return n === 0 ? 'aucun' : n === chemins.length ? 'tous' : 'partiel'
}

const MASQUE = { sm: 'hidden sm:table-cell', md: 'hidden md:table-cell' } as const

function CaseEnTete({ etat, onChange, desactivee }: { etat: 'aucun' | 'partiel' | 'tous'; onChange: () => void; desactivee: boolean }) {
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => { if (ref.current) ref.current.indeterminate = etat === 'partiel' }, [etat])
  return <input ref={ref} type="checkbox" checked={etat === 'tous'} onChange={onChange} disabled={desactivee}
    aria-label="Tout cocher dans ce dossier" />
}

/** Case d'une ligne ; « indéterminée » quand le dossier n'est choisi qu'en partie. */
function CaseLigne({ coche, partiel, onChange, libelle }: { coche: boolean; partiel: boolean; onChange: () => void; libelle: string }) {
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => { if (ref.current) ref.current.indeterminate = partiel && !coche }, [partiel, coche])
  return <input ref={ref} type="checkbox" checked={coche} onChange={onChange} aria-label={libelle} />
}

export default function TableauDossiers<L extends LigneDossier>({
  lignes, colonnes, onOuvrir, onFichier, sousNom, mode = 'aucune', selection, selectionnable,
  dossiersDabord = false, reste = 0, texteVide = 'Dossier vide.', titrePart = 'Part',
  afficherPart = true, compact = false, classeLigne, caseEnTete = true, fichierCliquable,
}: {
  lignes: readonly L[]
  colonnes: Colonne<L>[]
  /** Descendre dans un dossier ; sans ce rappel, le nom d'un dossier est un simple texte (icône Folder). */
  onOuvrir?: (ligne: L) => void
  /** Ouvrir un fichier (sa fiche) ; sans ce rappel, le nom d'un fichier n'est pas cliquable. */
  onFichier?: (ligne: L) => void
  /** Sous le nom : une mention propre à l'écran (« irait dans … »). */
  sousNom?: (ligne: L) => ReactNode
  mode?: ModeSelection
  selection?: Selection
  /** Lignes qu'on peut cocher (toutes par défaut). */
  selectionnable?: (ligne: L) => boolean
  dossiersDabord?: boolean
  /** Éléments plus petits non listés. */
  reste?: number
  texteVide?: string
  titrePart?: string
  /** Colonne « Part » (barre + %) ; masquée quand elle n'a pas de sens (partages, listes sans poids). */
  afficherPart?: boolean
  /** Rendu serré (texte xs, lignes basses) pour les petits conteneurs. */
  compact?: boolean
  /** Classes ajoutées à une ligne (fond rouge d'un partage en panne, par exemple). */
  classeLigne?: (ligne: L) => string | undefined
  /** Case d'en-tête « Tout cocher » (vraie par défaut en sélection multiple). */
  caseEnTete?: boolean
  /** Ligne par ligne : le nom du fichier est-il cliquable ? (faux = texte simple, pas de bouton mort). Vrai par défaut. */
  fichierCliquable?: (ligne: L) => boolean
}) {
  const cellule = compact ? 'px-3 py-1' : 'px-3 py-1.5'
  const triees = useMemo(() => trierParPoids(lignes, dossiersDabord), [lignes, dossiersDabord])
  const multiple = mode === 'multiple' && selection !== undefined
  const cochables = useMemo(() => triees.filter(l => !selectionnable || selectionnable(l)).map(l => l.chemin),
    [triees, selectionnable])
  const enTete = multiple ? etatEnTete(cochables, selection.choisis) : 'aucun'

  const basculer = (chemin: string) => {
    if (!selection) return
    const s = new Set(selection.choisis)
    if (s.has(chemin)) s.delete(chemin)
    else s.add(chemin)
    selection.onChanger(s)
  }
  const basculerTout = () => {
    if (!selection) return
    const s = new Set(selection.choisis)
    if (enTete === 'tous') cochables.forEach(c => s.delete(c))
    else cochables.forEach(c => s.add(c))
    selection.onChanger(s)
  }

  return (
    <div className="overflow-x-auto border border-gray-200 rounded-lg">
      <table className={clsx('w-full', compact ? 'text-xs' : 'text-sm')}>
        <thead className="bg-gray-50 text-xs text-gray-500">
          <tr>
            {multiple && <th className="px-3 py-2 w-8">
              {caseEnTete
                ? <CaseEnTete etat={enTete} onChange={basculerTout} desactivee={cochables.length === 0} />
                : <span className="sr-only">Sélection</span>}</th>}
            <th className="text-left font-medium px-3 py-2">Nom</th>
            {afficherPart && <th className={clsx('text-left font-medium px-3 py-2', compact ? 'w-24' : 'w-48')}>{titrePart}</th>}
            {colonnes.map(c => (
              <th key={c.cle} title={c.info}
                className={clsx('font-medium px-3 py-2', c.alignement === 'gauche' ? 'text-left' : 'text-right',
                  c.masquer && MASQUE[c.masquer])}>{c.titre}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {triees.map(l => (
            <tr key={l.chemin} className={clsx('hover:bg-gray-50', multiple && selection.choisis.has(l.chemin) && 'bg-blue-50/50', classeLigne?.(l))}>
              {multiple && <td className={cellule}>
                {(!selectionnable || selectionnable(l)) && (
                  <CaseLigne coche={selection.choisis.has(l.chemin)} partiel={selection.partiels?.has(l.chemin) ?? false}
                    onChange={() => basculer(l.chemin)} libelle={`Cocher ${l.nom}`} />
                )}
              </td>}
              <td className={clsx(cellule, 'max-w-[16rem]')}>
                {l.est_dossier
                  ? !onOuvrir
                    ? <span className="flex items-center gap-1.5 min-w-0"><Folder size={14} className="text-gray-400 shrink-0" /><span className="truncate">{l.nom}</span></span>
                    : <button type="button" onClick={() => onOuvrir(l)} className="flex items-center gap-1.5 text-blue-700 hover:underline min-w-0">
                        <Folder size={14} className="shrink-0" /><span className="truncate">{l.nom}</span></button>
                  : onFichier && (!fichierCliquable || fichierCliquable(l))
                    ? <button type="button" onClick={() => onFichier(l)} className="flex items-center gap-1.5 text-gray-800 hover:underline min-w-0">
                        <FileText size={14} className="text-gray-400 shrink-0" /><span className="truncate">{l.nom}</span></button>
                    : <span className="flex items-center gap-1.5 min-w-0"><FileText size={14} className="text-gray-400 shrink-0" /><span className="truncate">{l.nom}</span></span>}
                {sousNom?.(l)}
              </td>
              {afficherPart && <td className={cellule}><Barre pourcent={l.pourcent} /></td>}
              {colonnes.map(c => (
                <td key={c.cle} className={clsx(cellule,c.alignement === 'gauche' ? 'text-left' : 'text-right tabular-nums whitespace-nowrap',
                  c.masquer && MASQUE[c.masquer], c.classeCellule?.(l))}>{c.rendu(l)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {reste > 0 && <p className="text-xs text-gray-500 px-3 py-2">… et {nombre(reste)} élément(s) plus petits.</p>}
      {lignes.length === 0 && <p className="text-sm text-gray-500 px-3 py-4">{texteVide}</p>}
    </div>
  )
}
