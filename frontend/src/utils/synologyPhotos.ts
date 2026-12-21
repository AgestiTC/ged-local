/**
 * Où se trouve une photo dans Synology Photos, d'après son chemin sur le NAS (plan docs/plan-photos-synology.md).
 * Synology Photos lit deux endroits, fixés par lui : le partage `photo` (espace partagé) et, pour chaque compte,
 * `homes/<compte>/Photos` (espace personnel). Fonctions pures.
 */
const MEDIAS = new Set(['jpg', 'jpeg', 'heic', 'heif', 'png', 'gif', 'webp', 'tif', 'tiff', 'bmp',
  'arw', 'cr2', 'cr3', 'dng', 'nef', 'orf', 'raf', 'rw2', 'mp4', 'mov', 'm4v', 'avi', '3gp'])

export interface PlaceSynology {
  /** « Espace partagé » ou « Espace personnel de Tom ». */
  espace: string
  /** Dossier dans cet espace, « / » entre les niveaux ; vide = la racine. */
  dossier: string
}

/** Un DOSSIER, écrit `smb://hote/partage/…` ou `\\hote\partage\…`. null s'il n'est pas dans Synology Photos. */
export function placeDuDossier(chemin?: string | null): PlaceSynology | null {
  const uni = (chemin ?? '').replace(/\\/g, '/')
  const m = /^(?:smb:)?\/\/[^/]+\/(.+)$/i.exec(uni)
  if (!m) return null
  const [partage, ...reste] = m[1].split('/').filter(Boolean)
  if (partage?.toLowerCase() === 'photo') return { espace: 'Espace partagé', dossier: reste.join('/') }
  if (partage?.toLowerCase() === 'homes' && reste[1]?.toLowerCase() === 'photos') {
    return { espace: `Espace personnel de ${reste[0]}`, dossier: reste.slice(2).join('/') }
  }
  return null
}

/** Une PHOTO (ou une vidéo) : le dossier où elle se range. null si ce n'en est pas une, ou si elle est ailleurs. */
export function placeDeLaPhoto(chemin?: string | null): PlaceSynology | null {
  const uni = (chemin ?? '').replace(/\\/g, '/')
  const coupe = uni.lastIndexOf('/')
  const nom = uni.slice(coupe + 1)
  const ext = nom.includes('.') ? nom.split('.').pop()!.toLowerCase() : ''
  return MEDIAS.has(ext) ? placeDuDossier(uni.slice(0, coupe)) : null
}

/** « Espace partagé › MaTo › livres ». */
export const placeLisible = (p: PlaceSynology) => [p.espace, ...p.dossier.split('/').filter(Boolean)].join(' › ')
