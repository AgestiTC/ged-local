/**
 * ExplorerSource — « Explorer » une source de fichiers (local / SMB) pour choisir quoi indexer.
 *
 * Extrait de `SourcesManager` : la navigation vient de l'explorateur commun (`useNiveaux` + `sourceSmb`),
 * l'écran ne garde que la sélection et l'indexation.
 *  - à la racine d'un serveur SMB, une case = un PARTAGE ENTIER à indexer (l'affinage se fait ensuite
 *    via « Indexés → Gérer ») ; cliquer le nom descend dans le partage ;
 *  - ailleurs, les dossiers cochés du niveau courant, sinon le dossier courant lui-même.
 * Rien n'est coché automatiquement à la navigation (le pré-cochage indexait tout un partage alors qu'on
 * ne voulait qu'un dossier) : « Tout cocher » est une action explicite, via la case d'en-tête.
 */
import { useMemo, useState } from 'react'
import { AlertTriangle, Download, FolderOpen, RefreshCw, X } from 'lucide-react'
import { sourcesApi, extractApiError, type Source } from '../../api'
import { useToast } from '../common/Toast'
import ExplorateurDossiers from '../explorateur/ExplorateurDossiers'
import { useNiveaux } from '../explorateur/useNiveaux'
import { decouperUriSmb, sourceSmb } from './sourceSmb'

export default function ExplorerSource({ source, onClose, onModifier }: {
  source: Source
  onClose: () => void
  /** « Modifier la source » : le parent ferme l'explorateur et ouvre le formulaire. */
  onModifier: (source: Source) => void
}) {
  const toast = useToast()
  const [coches, setCoches] = useState<Set<string>>(new Set())
  const [errExpl, setErrExpl] = useState<string | null>(null)   // cause d'échec de l'exploration
  const [indexing, setIndexing] = useState(false)

  // Source mémorisée : un nouvel objet à chaque rendu relancerait le chargement de la racine.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const src = useMemo(() => sourceSmb(source, { fichiers: true }), [source.id])
  const { courant, fil, lignes, chargement, ouvrir, aller } = useNiveaux(src, {
    onErreur: (e, _chemin, premier) => {
      // Le backend explique la cause (ex. secret déchiffrable → « re-saisis le mot de passe »).
      // L'avaler laissait l'utilisateur devant un « Aucun partage » incompréhensible.
      const message = extractApiError(e, premier ? 'Exploration impossible' : 'Dossier illisible')
      if (premier) setErrExpl(message)
      toast.error(message)
    },
  })

  const smb = source.type === 'smb'
  const racineSmb = smb && !courant
  const partageEtChemin = (cle: string) => (smb ? decouperUriSmb(cle, source.hote ?? '') : { partage: undefined, chemin: cle })

  // Les cases du niveau courant seulement (à la racine SMB : les partages ; sinon : les dossiers).
  const cochesDuNiveau = lignes.filter(l => l.est_dossier && coches.has(l.chemin)).map(l => l.chemin)

  const indexerPartages = async () => {
    if (cochesDuNiveau.length === 0) return
    setIndexing(true)
    try {
      // Indexe EN ENTIER chaque partage coché (récursif).
      for (const uri of cochesDuNiveau) await sourcesApi.index(source.id, '/', partageEtChemin(uri).partage)
      toast.success(`Indexation lancée — ${cochesDuNiveau.length} partage(s) entier(s)`)
      setCoches(new Set())
    } catch (e) { toast.error(extractApiError(e, 'Indexation impossible')) } finally { setIndexing(false) }
  }

  const indexer = async () => {
    // Dossiers cochés de la vue courante ; sinon le dossier courant lui-même.
    const aIndexer = cochesDuNiveau.length > 0 ? cochesDuNiveau : [courant]
    setIndexing(true)
    try {
      for (const cle of aIndexer) {
        const { partage, chemin } = partageEtChemin(cle)
        await sourcesApi.index(source.id, chemin, partage)
      }
      toast.success(`Indexation lancée — ${aIndexer.length} dossier(s)`)
      setCoches(new Set())
    } catch (e) { toast.error(extractApiError(e, 'Indexation impossible')) } finally { setIndexing(false) }
  }

  const nbSel = cochesDuNiveau.length
  const masquerTableau = (chargement && lignes.length === 0) || (errExpl !== null && racineSmb && lignes.length === 0)

  return (
    <div className="border border-blue-200 rounded-lg p-3 bg-blue-50/40 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium flex items-center gap-1.5"><FolderOpen size={15} className="text-blue-600" /> {source.libelle}</span>
        <button type="button" onClick={onClose} aria-label="Fermer" className="p-1 text-gray-400 hover:text-gray-700"><X size={15} /></button>
      </div>

      {/* Cause d'échec renvoyée par le backend (au lieu d'un « Aucun partage » muet) */}
      {errExpl && (
        <div className="flex items-start gap-2 text-xs bg-red-50 border border-red-200 text-red-700 rounded-md px-3 py-2">
          <AlertTriangle size={14} className="shrink-0 mt-0.5" />
          <div className="flex-1">
            <p>{errExpl}</p>
            <button type="button" onClick={() => onModifier(source)}
              className="mt-1 underline hover:no-underline">Modifier la source (re-saisir le mot de passe)</button>
          </div>
        </div>
      )}

      {racineSmb && (
        <p className="text-xs text-gray-500">
          <strong>Coche</strong> un partage pour l'indexer en entier, ou <strong>clique son nom</strong> pour
          choisir des sous-dossiers. Tu pourras affiner ensuite via « Indexés → Gérer ».
        </p>
      )}

      <ExplorateurDossiers
        fil={fil}
        onAller={aller}
        classeDefilement="max-h-56 overflow-auto"
        tableau={masquerTableau ? null : {
          lignes,
          colonnes: [],
          compact: true,
          afficherPart: false,
          dossiersDabord: true,
          onOuvrir: ouvrir,
          mode: 'multiple',
          selection: { choisis: coches, onChanger: setCoches },
          selectionnable: l => l.est_dossier,
          texteVide: racineSmb ? 'Aucun partage sur ce serveur.' : 'Dossier vide.',
        }}
      />

      {racineSmb ? (
        nbSel > 0 && (
          <div className="flex justify-end pt-1">
            <button type="button" onClick={indexerPartages} disabled={indexing}
              className="flex items-center gap-2 text-sm px-3 py-2 rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
              <Download size={15} />
              {indexing ? 'Lancement…' : `Indexer ${nbSel} partage(s) entier(s)`}
            </button>
          </div>
        )
      ) : (
        <div className="flex justify-end">
          <button type="button" onClick={indexer} disabled={indexing}
            className="flex items-center gap-2 text-sm px-3 py-2 rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50">
            <Download size={15} />
            {indexing ? 'Lancement…' : (nbSel > 0 ? `Indexer la sélection (${nbSel})` : 'Indexer ce dossier')}
          </button>
        </div>
      )}

      {chargement && <p className="text-xs text-gray-400 flex items-center gap-1"><RefreshCw size={12} className="animate-spin" /> Chargement…</p>}
    </div>
  )
}
