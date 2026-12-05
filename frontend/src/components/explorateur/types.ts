/**
 * Explorateur de dossiers (maquette A, plan `docs/plan-explorateur-dossiers.md`) — types communs.
 *
 * Un seul rendu pour parcourir des dossiers, tiré de Rangement › Carte : emplacements en cartes à gauche,
 * descente dossier par dossier à droite (fil d'Ariane, tableau trié par poids, barre de part ÉCRITE en %).
 * Chaque écran ne fournit que ses données, ses colonnes, son mode de sélection et ses actions.
 */
import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'

/** Une ligne du tableau : un dossier (on y descend) ou un fichier du niveau. */
export interface LigneDossier {
  /** Identifiant de la ligne ET chemin où descendre pour un dossier. */
  chemin: string
  nom: string
  est_dossier: boolean
  /** Ce que mesure la part : octets (Rangement) ou nombre de documents (GED, Sources). Sert au tri. */
  poids: number
  /** Part du niveau, en %, écrite à côté de la barre. */
  pourcent: number
}

/** Une étape du fil d'Ariane ; la dernière est le dossier courant. */
export interface EtapeFil {
  libelle: string
  chemin: string
}

/** Une colonne chiffrée du tableau, propre à l'écran. */
export interface Colonne<L extends LigneDossier> {
  cle: string
  titre: ReactNode
  /** Infobulle de l'en-tête. */
  info?: string
  alignement?: 'gauche' | 'droite'
  /** Colonne masquée sur petit écran (`sm` : < 640 px, `md` : < 768 px). */
  masquer?: 'sm' | 'md'
  rendu: (ligne: L) => ReactNode
  /** Classes de la cellule selon la ligne (une couleur qui suit la valeur, par exemple). */
  classeCellule?: (ligne: L) => string | undefined
}

export type ModeSelection = 'aucune' | 'multiple'

/** Sélection multiple : les chemins cochés, gérés par l'écran. */
export interface Selection {
  choisis: ReadonlySet<string>
  /** Lignes à moitié cochées (dossier dont une partie seulement est choisie) : case « indéterminée ». */
  partiels?: ReadonlySet<string>
  onChanger: (choisis: Set<string>) => void
}

/**
 * Source de données d'un explorateur à chargement paresseux (consommée par `useNiveaux`).
 * `enfants('')` = la racine ; sinon le contenu du dossier `chemin`. Les lignes arrivent SANS `pourcent` :
 * le hook le calcule sur le niveau.
 */
export interface SourceExplorateur<L extends LigneDossier> {
  racine: EtapeFil
  enfants: (chemin: string) => Promise<Omit<L, 'pourcent'>[]>
}

/** Un emplacement, en carte dans la colonne de gauche. */
export interface CarteEmplacement {
  id: string | number
  libelle: string
  /** Adresse affichée sous le nom (racine, partage), en police fixe. */
  adresse: string
  Icone: LucideIcon
  /** Total lisible (« 1,2 To », « 12 345 documents »), ou « — ». */
  valeur: string
  /** Part du total, ou null pour ne pas afficher de barre. */
  pourcent: number | null
  /** Infobulle de la barre. */
  libellePart?: string
  /** Ligne d'état sous la barre (« NAS · scan terminé, il y a 2 h »). */
  etat?: ReactNode
  inactif?: boolean
}
