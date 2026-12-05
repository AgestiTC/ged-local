/**
 * sourceSmb — adaptateur « source de fichiers (SMB ou locale) → explorateur de dossiers ».
 *
 * SEUL endroit du front qui appelle `sourcesApi.browse` / `sourcesApi.shares` pour parcourir une source.
 * Les clés internes de l'explorateur sont des URI `smb://hôte/partage/chemin` (SMB) ou le chemin lui-même
 * (source locale) : une URI identifie sans ambiguïté un dossier ET son partage.
 *
 * Racine : SMB = `''` (la liste des partages) ; local = `'/'`.
 */
import { sourcesApi, type Source } from '../../api'
import type { LigneDossier, SourceExplorateur } from '../explorateur/types'

/** URI d'un dossier SMB ; `chemin` '/' = la racine du partage. PURE. */
export function uriSmb(hote: string, partage: string, chemin: string): string {
  return `smb://${hote}/${partage}${chemin === '/' ? '' : chemin}`
}

/** Découpe une URI `smb://hôte/partage/a/b` en partage + chemin (`/a/b`, ou `/` à la racine du partage). PURE. */
export function decouperUriSmb(uri: string, hote: string): { partage: string; chemin: string } {
  const reste = uri.startsWith(`smb://${hote}/`) ? uri.slice(`smb://${hote}/`.length) : uri.replace(/^smb:\/\/[^/]*\/?/, '')
  const i = reste.indexOf('/')
  return i < 0 ? { partage: reste, chemin: '/' } : { partage: reste.slice(0, i), chemin: reste.slice(i) || '/' }
}

/** Le choix « ce dossier » pour un dossier courant : [préfixe, libellé, choix] ; null à la racine SMB (les partages). PURE. */
export function choixDepuis(source: Source, courant: string): [string, string, { partage: string | null; chemin: string }] | null {
  if (source.type !== 'smb') return [courant, courant, { partage: null, chemin: courant }]
  if (!courant) return null
  const { partage, chemin } = decouperUriSmb(courant, source.hote ?? '')
  return [uriSmb(source.hote ?? '', partage, chemin), `${partage}${chemin === '/' ? '' : chemin}`, { partage, chemin }]
}

const joindre = (base: string, nom: string) => `${base.replace(/\/$/, '')}/${nom}`

/** Une ligne de l'explorateur : sans part (rien à mesurer ici), dossiers et fichiers au poids nul. */
export type LigneSource = LigneDossier

export function sourceSmb(source: Source, options: { fichiers?: boolean } = {}): SourceExplorateur<LigneSource> {
  const smb = source.type === 'smb'
  const hote = source.hote ?? ''
  return {
    racine: smb ? { libelle: 'Partages', chemin: '' } : { libelle: '/', chemin: '/' },
    enfants: async (chemin: string) => {
      // Racine SMB : les partages, comme autant de dossiers.
      if (smb && !chemin) {
        const partages = await sourcesApi.shares(source.id)
        return partages.map(sh => ({ chemin: uriSmb(hote, sh, '/'), nom: sh, est_dossier: true, poids: 0 }))
      }
      const cible = smb ? decouperUriSmb(chemin, hote) : { partage: undefined, chemin: chemin || '/' }
      const entrees = cible.partage === undefined
        ? await sourcesApi.browse(source.id, cible.chemin)
        : await sourcesApi.browse(source.id, cible.chemin, cible.partage)
      const cle = (nom: string) => {
        const p = joindre(cible.chemin, nom)
        return smb ? uriSmb(hote, cible.partage as string, p) : p
      }
      const dossiers = entrees.filter(e => e.dossier).map(e => ({ chemin: cle(e.nom), nom: e.nom, est_dossier: true, poids: 0 }))
      if (!options.fichiers) return dossiers
      const fichiers = entrees.filter(e => !e.dossier).slice(0, 50)
        .map(e => ({ chemin: cle(e.nom), nom: e.nom, est_dossier: false, poids: 0 }))
      return [...dossiers, ...fichiers]
    },
  }
}
