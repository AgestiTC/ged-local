/**
 * CarteDocument — LA carte d'un document dans la GED (étape 9 du plan cohérence-structure).
 * Affichage pur : l'appelant fournit les données et les actions, la carte ne connaît ni l'API ni les stores.
 * Remplace les quatre copies qui vivaient dans GEDPage (proposition, justificatif, résultat) et
 * AllDocumentsView (grille, liste). Trois variantes :
 *  - 'grille'   : carte non cliquable, case de sélection, catégorie, actions avec libellés ;
 *  - 'liste'    : une ligne compacte (le conteneur à séparateurs est chez l'appelant), actions en icônes ;
 *  - 'resultat' : carte cliquable (ouvre la fiche), badge de pertinence, résumé, tags, lien wiki.
 * Les actions sont rendues dans un ordre fixe ; une action absente n'affiche pas son bouton.
 */
import type { ReactNode } from 'react'
import { clsx } from 'clsx'
import { FileText, FolderOpen, Tag, Eye, Download, Copy, Trash2, Sparkles, BookOpen, ExternalLink } from 'lucide-react'
import type { Etiquette } from '../../api'
import { formatOctets } from '../../utils/format'
import { infosLisibles } from '../../utils/filtresInfos'
import type { InfosConnues } from '../../types'

type VarianteCarte = 'grille' | 'liste' | 'resultat'
type ActionCarte = 'apercu' | 'fiche' | 'telecharger' | 'copier' | 'corbeille'

export interface DocumentCarte {
  id: string
  nom: string
  extension?: string
  taille_octets?: number
  wiki_url?: string | null
  /** false = proposé malgré le filtre de pertinence : carte atténuée. */
  pertinent?: boolean
  infos?: InfosConnues | null
  metadonnees_ia?: { categorie?: string | null; tags?: string[]; resume?: string | null } | null
}

interface CarteDocumentProps {
  document: DocumentCarte
  variante: VarianteCarte
  /** Pertinence : étiquette en clair, ou % si l'étiquette manque. */
  score?: { pct: number; etiquette?: Etiquette }
  /** Remplace le badge de score (justificatif : employeur / période). */
  badge?: ReactNode
  /** Remplace « EXT · taille ». */
  sousTitre?: string
  selectionne?: boolean
  /** Carte ouverte dans le panneau (variante resultat). */
  actif?: boolean
  accent?: 'bleu' | 'violet'
  onOuvrir?: (id: string) => void
  onBasculerSelection?: (id: string) => void
  actions?: Partial<Record<ActionCarte, () => void>>
}

const ETIQUETTES: Record<Etiquette, { label: string; classe: string }> = {
  elevee: { label: 'Élevée', classe: 'bg-green-50 text-green-700' },
  moyenne: { label: 'Moyenne', classe: 'bg-amber-50 text-amber-700' },
  faible: { label: 'Faible', classe: 'bg-gray-100 text-gray-500' },
}

/**
 * Pertinence d'un résultat, en clair. On affiche une ÉTIQUETTE plutôt que le % : ce dernier
 * est normalisé par le meilleur du lot, donc le premier résultat vaut toujours ~100 % même
 * quand il est hors-sujet — un chiffre plus trompeur qu'informatif. Le % reste en info-bulle.
 */
function BadgePertinence({ etiquette, pct }: { etiquette?: Etiquette; pct: number }) {
  if (!etiquette) return <span className="text-xs text-blue-600 font-semibold shrink-0">{pct}%</span>
  const { label, classe } = ETIQUETTES[etiquette]
  return (
    <span className={clsx('text-xs font-medium px-1.5 py-0.5 rounded-full shrink-0', classe)}
      title={`Pertinence ${label.toLowerCase()} — score relatif au lot : ${pct} %`}>
      {label}
    </span>
  )
}

function sousTitreDe(d: DocumentCarte): string {
  return [(d.extension || '').toUpperCase(), formatOctets(d.taille_octets, { absent: '' })].filter(Boolean).join(' · ')
}

/** Barre d'actions, dans l'ordre fixe aperçu / fiche / télécharger / copier / corbeille. */
function BarreActions({ document: d, variante, actions }: { document: DocumentCarte; variante: VarianteCarte; actions: NonNullable<CarteDocumentProps['actions']> }) {
  const libelles = variante !== 'liste'
  const { apercu, fiche, telecharger, copier, corbeille } = actions
  return (
    <>
      {d.wiki_url ? (
        // Carte « livre » (wiki) : on ouvre la page dans le wiki, pas de fichier à télécharger.
        <a href={d.wiki_url} target="_blank" rel="noopener noreferrer" title="Ouvrir la page dans le wiki"
          aria-label={libelles ? undefined : 'Ouvrir dans le wiki'}
          className="flex items-center gap-1 text-xs px-2 py-1 text-blue-600 hover:bg-blue-50 rounded">
          <BookOpen size={13} />{libelles && <> Ouvrir dans le wiki <ExternalLink size={11} className="text-blue-400" /></>}
        </a>
      ) : apercu && (
        <button type="button" onClick={apercu} title="Aperçu du fichier"
          className="flex items-center gap-1 text-xs px-2 py-1 text-blue-600 hover:bg-blue-50 rounded">
          <Eye size={13} />{libelles && ' Aperçu'}
        </button>
      )}
      {fiche && (
        <button type="button" onClick={fiche} title="Fiche IA : résumé, catégorie, tags (éditables), entités"
          className="flex items-center gap-1 text-xs px-2 py-1 text-violet-600 hover:bg-violet-50 rounded">
          <Sparkles size={13} />{libelles && ' Fiche'}
        </button>
      )}
      {!d.wiki_url && telecharger && (
        <button type="button" onClick={telecharger} title="Télécharger l'original" aria-label="Télécharger l'original"
          className="flex items-center gap-1 text-xs px-2 py-1 text-gray-500 hover:bg-gray-50 rounded">
          <Download size={13} />
        </button>
      )}
      {!d.wiki_url && copier && (
        <button type="button" onClick={copier} title="Copier le chemin (UNC)" aria-label="Copier le chemin (UNC)"
          className="flex items-center gap-1 text-xs px-2 py-1 text-gray-500 hover:bg-gray-50 rounded">
          <Copy size={13} />
        </button>
      )}
      {!d.wiki_url && corbeille && (
        <button type="button" onClick={corbeille} title="Déplacer vers la corbeille (À supprimer)" aria-label="Déplacer vers la corbeille"
          className="flex items-center gap-1 text-xs px-2 py-1 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded">
          <Trash2 size={13} />
        </button>
      )}
    </>
  )
}

export default function CarteDocument({
  document: d, variante, score, badge, sousTitre, selectionne = false, actif = false, accent = 'bleu',
  onOuvrir, onBasculerSelection, actions = {},
}: CarteDocumentProps) {
  const meta = d.metadonnees_ia
  const categorie = meta?.categorie || ''
  const ligne2 = sousTitre ?? sousTitreDe(d)
  const infos = infosLisibles(d.infos)
  const aDesActions = Object.values(actions).some(Boolean) || !!d.wiki_url
  const arret = (e: { stopPropagation: () => void }) => e.stopPropagation()
  const caseSelection = onBasculerSelection && (
    <input type="checkbox" checked={selectionne} onClick={arret} onChange={() => onBasculerSelection(d.id)}
      className={clsx('w-4 h-4 accent-amber-600 shrink-0', variante !== 'liste' && 'mt-0.5')}
      aria-label={`Sélectionner ${d.nom}`} />
  )

  // ── Une ligne compacte ──
  if (variante === 'liste') {
    return (
      <div className={clsx('flex items-center gap-2 px-3 py-1.5', selectionne ? 'bg-amber-50' : 'hover:bg-gray-50')}>
        {caseSelection}
        <FileText size={14} className="text-gray-400 shrink-0" />
        <span className="text-sm text-gray-800 truncate flex-1 min-w-0" title={d.nom}>{d.nom}</span>
        {infos && <span className="hidden md:inline text-xs text-gray-500 truncate max-w-[40%] shrink-0" title={infos}>{infos}</span>}
        {categorie && <span className="hidden md:inline text-xs px-1.5 py-0.5 bg-blue-50 text-blue-700 rounded-full shrink-0">{categorie}</span>}
        <span className="text-xs text-gray-400 shrink-0 w-28 text-right">{ligne2}</span>
        <div className="flex items-center gap-0.5 shrink-0"><BarreActions document={d} variante={variante} actions={actions} /></div>
      </div>
    )
  }

  const resultat = variante === 'resultat'
  const violet = accent === 'violet'
  // Carte de résultat : le titre est LE bouton d'ouverture (clavier, lecteurs d'écran). La case et les
  // actions en sont des frères, jamais des enfants : pas de bouton imbriqué dans un bouton.
  const ouvrable = resultat && !!onOuvrir
  const blocTitre = (
    <>
      <p className="text-sm font-medium text-gray-800 truncate" title={d.nom}>{d.nom}</p>
      <p className="text-xs text-gray-400">{ligne2}</p>
      {infos && <p className="text-xs text-gray-600 truncate" title={infos}>{infos}</p>}
    </>
  )
  const enTete = (
    <div className="flex items-start gap-2 mb-2">
      {caseSelection}
      <FileText size={15} className="text-gray-400 mt-0.5 shrink-0" />
      {ouvrable ? (
        <button type="button" onClick={e => { e.stopPropagation(); onOuvrir?.(d.id) }}
          className="flex-1 min-w-0 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 rounded">
          {blocTitre}
        </button>
      ) : (
        <div className="flex-1 min-w-0">{blocTitre}</div>
      )}
      {badge ?? (score && <BadgePertinence etiquette={score.etiquette} pct={score.pct} />)}
    </div>
  )

  if (!resultat) {
    // ── Carte de grille : non cliquable ──
    return (
      <div className={clsx('bg-white border rounded-lg p-3 hover:shadow-sm transition-all',
        selectionne ? 'border-amber-300 ring-1 ring-amber-200' : 'border-gray-200 hover:border-blue-300')}>
        {enTete}
        {categorie && (
          <span className="inline-flex items-center gap-1 text-xs px-1.5 py-0.5 bg-blue-50 text-blue-700 rounded-full mb-2">
            <FolderOpen size={9} />{categorie}
          </span>
        )}
        {aDesActions && (
          <div className="flex items-center gap-1 pt-1 border-t border-gray-100">
            <BarreActions document={d} variante={variante} actions={actions} />
          </div>
        )}
      </div>
    )
  }

  // ── Carte de résultat : un clic ouvre la fiche ──
  const tags = (meta?.tags ?? []).slice(0, 3)
  return (
    // Conteneur neutre : le clic souris sur toute la carte ouvre la fiche (confort), mais le contrôle
    // accessible est le bouton du titre ; aucun rôle ARIA ici, donc aucun bouton dans un bouton.
    <div onClick={() => onOuvrir?.(d.id)}
      className={clsx('bg-white border rounded-lg p-3 cursor-pointer transition-all hover:shadow-sm',
        actif ? (violet ? 'border-violet-400 shadow-sm' : 'border-blue-400 shadow-sm')
          : (violet ? 'border-gray-200 hover:border-violet-300' : 'border-gray-200 hover:border-blue-300'),
        // Proposé malgré le gate → atténué, pour qu'il ne se confonde pas avec un vrai résultat.
        d.pertinent === false && 'opacity-60 border-dashed')}>
      {enTete}
      {meta?.resume && <p className="text-xs text-gray-600 line-clamp-2 mb-2 leading-relaxed">{meta.resume}</p>}
      {(categorie || tags.length > 0) && (
        <div className="flex flex-wrap gap-1">
          {categorie && (
            <span className="text-xs px-1.5 py-0.5 bg-blue-50 text-blue-700 rounded-full flex items-center gap-1">
              <FolderOpen size={9} />{categorie}
            </span>
          )}
          {tags.map(tag => (
            <span key={tag} className="text-xs px-1.5 py-0.5 bg-gray-100 text-gray-600 rounded-full flex items-center gap-1">
              <Tag size={9} />{tag}
            </span>
          ))}
        </div>
      )}
      {aDesActions && (
        <div className="flex items-center gap-1 mt-2 pt-2 border-t border-gray-100" onClick={arret}>
          <BarreActions document={d} variante={variante} actions={actions} />
        </div>
      )}
    </div>
  )
}
