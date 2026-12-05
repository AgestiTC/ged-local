/**
 * SmbFolderPicker — sélection d'UN dossier de périmètre (partages → arborescence)
 * ==============================================================================
 * Enveloppe fine sur l'explorateur commun (`components/explorateur/`) : la navigation vient de `useNiveaux`,
 * les appels réseau de `sourceSmb`. L'utilisateur descend puis clique « Choisir ce dossier » ; on renvoie
 * le préfixe de chemin (`smb://hôte/partage/…`) et un libellé lisible, sans indexer ni déplacer quoi que ce soit.
 */
import { useMemo } from 'react'
import { FolderOpen, RefreshCw, X, Check } from 'lucide-react'
import { extractApiError, type Source } from '../../api'
import { useToast } from '../common/Toast'
import ExplorateurDossiers from '../explorateur/ExplorateurDossiers'
import { useNiveaux } from '../explorateur/useNiveaux'
import { choixDepuis, sourceSmb } from './sourceSmb'

export default function SmbFolderPicker({ source, onPick, onClose, libelleBouton = 'Choisir ce dossier' }: {
  source: Source
  /** `choix` : le partage et le dossier séparés (SMB), pour qui ne veut pas redécouper l'URI. */
  onPick: (prefixe: string, label: string, choix?: { partage: string | null; chemin: string }) => void
  onClose: () => void
  /** Texte du bouton de choix (ex. « Déclarer ce dossier » quand le choix suffit à agir). */
  libelleBouton?: string
}) {
  const toast = useToast()
  // Source mémorisée : un nouvel objet à chaque rendu relancerait le chargement de la racine.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const src = useMemo(() => sourceSmb(source), [source.id])
  const { courant, fil, lignes, chargement, erreur, ouvrir, aller } = useNiveaux(src, {
    onErreur: (_e, _chemin, premier) => toast.error(premier ? 'Exploration impossible' : 'Dossier illisible'),
  })

  const choix = choixDepuis(source, courant)
  const racineSmb = source.type === 'smb' && !courant

  return (
    <div className="border border-blue-200 rounded-lg p-3 bg-blue-50/40">
      <div className="flex items-center justify-between mb-2">
        <span className="text-sm font-medium flex items-center gap-1.5">
          <FolderOpen size={15} className="text-blue-600" /> Choisir un dossier — {source.libelle}
        </span>
        <button type="button" onClick={onClose} aria-label="Fermer" className="p-1 text-gray-400 hover:text-gray-700"><X size={15} /></button>
      </div>

      <ExplorateurDossiers
        fil={fil}
        onAller={aller}
        actions={choix && (
          <button type="button" onClick={() => onPick(choix[0], choix[1], choix[2])} disabled={chargement}
            title={chargement ? 'Chargement en cours…' : undefined}
            className="flex items-center gap-1 shrink-0 text-xs px-2.5 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-wait">
            <Check size={13} /> {libelleBouton}
          </button>
        )}
        classeDefilement="max-h-56 overflow-auto bg-white"
        tableau={chargement && lignes.length === 0 ? null : {
          lignes,
          colonnes: [],
          compact: true,
          afficherPart: false,
          onOuvrir: ouvrir,
          // La cause d'un échec prime sur « aucun partage » : l'utilisateur doit savoir pourquoi la liste est vide.
          texteVide: erreur ? extractApiError(erreur, racineSmb ? 'Exploration impossible' : 'Dossier illisible')
            : racineSmb
            ? 'Aucun partage (ou identifiants requis).'
            : `Aucun sous-dossier — clique « ${libelleBouton} » pour prendre celui-ci.`,
        }}
      />

      {chargement && <p className="text-xs text-gray-400 mt-2 flex items-center gap-1"><RefreshCw size={12} className="animate-spin" /> Chargement…</p>}
    </div>
  )
}
