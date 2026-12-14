/**
 * Doublons › Copies sur disque, vues dossier par dossier (plan `docs/plan-explorateur-dossiers.md`).
 * Même explorateur que partout ; la part se mesure en volume des fichiers qui ont une copie quelque part.
 * Les emplacements sont le premier niveau. Lecture seule, depuis l'inventaire.
 */
import { useState } from 'react'
import { Loader2 } from 'lucide-react'
import { duplicatesApi, extractApiError, type LigneCopies, type NiveauCopies } from '../../api'
import { nombre, tailleLisible } from '../../utils/formatInventaire'
import { useToast } from '../common/Toast'
import ExplorateurDossiers from '../explorateur/ExplorateurDossiers'
import { useNiveaux } from '../explorateur/useNiveaux'
import type { Colonne, LigneDossier, SourceExplorateur } from '../explorateur/types'

type Ligne = LigneDossier & { copie: LigneCopies }
type Bilan = Omit<NiveauCopies, 'lignes'>

/** « 3:Films/2020 » : l'emplacement puis le dossier ; '' = la liste des emplacements. */
const cle = (l: LigneCopies) => `${l.emplacement_id}:${l.chemin}`
const COLONNES: Colonne<Ligne>[] = [
  { cle: 'octets', titre: 'En double', rendu: l => tailleLisible(l.copie.octets) },
  { cle: 'fichiers', titre: 'Fichiers', masquer: 'sm', rendu: l => (l.est_dossier ? nombre(l.copie.fichiers) : '') },
]
/** Où sont les autres exemplaires : une colonne sur grand écran, sous le nom du fichier sur un téléphone. */
const AILLEURS: Colonne<Ligne> = {
  cle: 'ailleurs', titre: 'Autres exemplaires', alignement: 'gauche', masquer: 'sm',
  rendu: l => <Ailleurs copie={l.copie} className="" />,
}

function Ailleurs({ copie, className }: { copie: LigneCopies; className: string }) {
  if (!copie.autres?.length) return null
  const reste = (copie.nb_autres ?? 0) - copie.autres.length
  return (
    <ul className={`text-xs text-gray-500 ${className}`}>
      {copie.autres.map(a => (
        <li key={`${a.emplacement}:${a.chemin}`} className="[overflow-wrap:anywhere]">aussi dans {a.emplacement} › {a.chemin}</li>
      ))}
      {reste > 0 && <li>et {nombre(reste)} autre(s) exemplaire(s)</li>}
    </ul>
  )
}

export default function CopiesParDossier() {
  const toast = useToast()
  const [bilans, setBilans] = useState<Record<string, Bilan>>({})
  // Source créée une seule fois : `useNiveaux` revient à la racine quand elle change.
  const [source] = useState<SourceExplorateur<Ligne>>(() => ({
    racine: { libelle: 'Tous les emplacements', chemin: '' },
    enfants: async chemin => {
      const i = chemin.indexOf(':')
      const { lignes, ...bilan } = await (i < 0 ? duplicatesApi.copiesParDossier()
        : duplicatesApi.copiesParDossier(Number(chemin.slice(0, i)), chemin.slice(i + 1)))
      setBilans(b => ({ ...b, [chemin]: bilan }))
      return lignes.map(l => ({ chemin: cle(l), nom: l.nom, est_dossier: l.est_dossier, poids: l.octets, copie: l }))
    },
  }))
  const n = useNiveaux<Ligne>(source, { onErreur: e => toast.error(extractApiError(e, 'Lecture des copies impossible')) })
  const bilan = bilans[n.courant]
  const avecFichiers = n.lignes.some(l => !l.est_dossier)

  return (
    <ExplorateurDossiers<Ligne>
      fil={n.fil}
      onAller={n.aller}
      actions={n.chargement ? <Loader2 size={16} className="animate-spin text-gray-400" aria-label="Chargement" /> : undefined}
      avantTableau={<p className="text-xs text-gray-500">
        Volume des fichiers présents en plusieurs exemplaires. Chaque exemplaire est compté là où il se trouve : ce n'est
        pas la place à gagner, qui est donnée en haut de page.
      </p>}
      totaux={bilan && <>
        <span><strong>{tailleLisible(bilan.octets)}</strong> en double ici</span>
        <span>{nombre(bilan.fichiers)} fichier(s)</span>
      </>}
      tableau={bilan ? {
        lignes: n.lignes, colonnes: avecFichiers ? [AILLEURS, ...COLONNES] : COLONNES, onOuvrir: n.ouvrir, reste: bilan.reste,
        sousNom: l => <Ailleurs copie={l.copie} className="mt-0.5 sm:hidden" />, texteVide: 'Aucune copie ici.',
        afficherPart: n.lignes.some(l => l.est_dossier), dossiersDabord: true,   // la part ne dit rien entre fichiers seuls
      } : n.erreur && !n.chargement ? { lignes: [], colonnes: COLONNES, texteVide: 'Lecture impossible.' } : null}
    />
  )
}
