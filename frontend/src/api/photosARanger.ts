/** Rangement › Photos : les photos hors de Synology Photos (/api/inventaire/photos), et à qui elles sont (étape 3). Rien ne
 *  se déplace ici : « Préparer » pose des propositions validées, un lot de Rangement les range (aperçu, annulation). */
import { apiClient } from './client'

/** Un dossier qui contient DIRECTEMENT des photos ; les sous-dossiers ont leur propre ligne. */
export interface DossierPhotos {
  /** `smb://nas/homes/Tom/…` */
  chemin: string
  /** Un des `endroits`. */
  endroit: string
  photos: number
  /** Images du même dossier sans date d'appareil : logos, scans, images reçues. */
  autres: number
  a_lire: number
  octets: number
  /** Première et dernière prise de vue, AAAA-MM-JJ. */
  de: string
  a: string
  /** Commune → nombre de photos. */
  lieux: Record<string, number>
  /** Probablement déjà dans Synology Photos. */
  deja: number
  /** Probablement en plusieurs exemplaires, mais aucun dans Synology Photos. */
  doubles: number
}

export interface EndroitPhotos { chemin: string; images: number; photos: number; a_lire: number }

export type ChoixPhotos = 'thomas' | 'marie_laure' | 'commun' | 'laisser'
/** `dossier` : le dossier garde son nom dans `Photos/` ; `mois` : `Photos/AAAA/AAAA-MM`. */
export type ModePhotos = 'dossier' | 'mois'

/** La décision d'un dossier ; elle vaut aussi pour ses sous-dossiers qui n'ont pas la leur. */
export interface DecisionPhotos {
  chemin: string
  choix: ChoixPhotos
  mode: ModePhotos
  decide_par: string | null
  decide_le: string | null
  /** L'emplacement qui la rangera ; `null` : voir `attente`. */
  emplacement_id: number | null
  /** `emplacement` : le dossier n'est dans aucun emplacement du Rangement ; `arrivee` : sa destination (le partage `photo`,
   * un autre compte) n'en est pas un. */
  attente: 'emplacement' | 'arrivee' | null
}

/** Un emplacement SMB du Rangement, avec ses photos préparées qui attendent un lot. */
export interface EmplacementPhotos { id: number; libelle: string; racine: string; preparees: number }

export interface PhotosARanger {
  /** Photos des sauvegardes de téléphone, laissées de côté. */
  telephone: number
  endroits: EndroitPhotos[]
  dossiers: DossierPhotos[]
  decisions: DecisionPhotos[]
  emplacements: EmplacementPhotos[]
}

export interface Preparation {
  preparees: number
  /** Probablement déjà dans Synology Photos : laissées où elles sont. */
  doublons: number
  /** Leur destination (le partage `photo`, un autre compte) n'est pas un emplacement du Rangement. */
  sans_arrivee: number
  laissees: number
  /** Pas vues au dernier scan de l'emplacement. */
  introuvables: number
  /** Déjà décidées dans le Plan de classement. */
  deja_decidees: number
  retirees: number
}

export const photosApi = {
  lister: () => apiClient.get<PhotosARanger>('/inventaire/photos', { timeout: 120_000 }).then(r => r.data),
  /** `choix` null : retirer la décision. */
  decider: (chemins: string[], choix: ChoixPhotos | null, mode: ModePhotos) =>
    apiClient.put<{ dossiers: number; propositions_retirees: number }>('/inventaire/photos/decisions', { chemins, choix, mode })
      .then(r => r.data),
  preparer: (emplacementId: number) =>
    apiClient.post<Preparation>(`/inventaire/photos/preparer/${emplacementId}`, null, { timeout: 120_000 }).then(r => r.data),
}
