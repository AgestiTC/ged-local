/** Rangement › Photos : les photos hors de Synology Photos (/api/inventaire/photos). Lecture seule. */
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
export interface PhotosARanger {
  /** Photos des sauvegardes de téléphone, laissées de côté. */
  telephone: number
  endroits: EndroitPhotos[]
  dossiers: DossierPhotos[]
}

export const photosApi = {
  lister: () => apiClient.get<PhotosARanger>('/inventaire/photos', { timeout: 120_000 }).then(r => r.data),
}
