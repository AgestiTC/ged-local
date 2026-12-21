/** Rangement › Photos : du dossier direct (serveur) au niveau affiché, sous-dossiers additionnés. Fonctions pures. */
import type { ChoixPhotos, DecisionPhotos, DossierPhotos } from '../../api/photosARanger'
import type { EtapeFil, LigneDossier } from '../explorateur/types'

export type SommePhotos = Omit<DossierPhotos, 'chemin' | 'endroit'>
export type LignePhotos = LigneDossier & SommePhotos

export function additionner(dossiers: readonly SommePhotos[]): SommePhotos {
  const s: SommePhotos = { photos: 0, autres: 0, a_lire: 0, octets: 0, de: '', a: '', lieux: {}, deja: 0, doubles: 0 }
  for (const d of dossiers) {
    for (const k of ['photos', 'autres', 'a_lire', 'octets', 'deja', 'doubles'] as const) s[k] += d[k]
    if (!s.de || d.de < s.de) s.de = d.de
    if (d.a > s.a) s.a = d.a
    for (const [lieu, n] of Object.entries(d.lieux)) s.lieux[lieu] = (s.lieux[lieu] ?? 0) + n
  }
  return s
}

const dansOuSous = (chemin: string, racine: string) => chemin === racine || chemin.startsWith(`${racine}/`)
export const sous = (dossiers: readonly DossierPhotos[], racine: string) => dossiers.filter(d => dansOuSous(d.chemin, racine))

/** Les sous-dossiers de `chemin`, et une ligne pour les photos posées directement dedans. Une suite de dossiers qui n'en
 *  contiennent qu'un seul tient sur une ligne : « site_web / amis / Irlande ». */
export function niveau(dossiers: readonly DossierPhotos[], chemin: string): LignePhotos[] {
  const dedans = sous(dossiers, chemin)
  const total = dedans.reduce((n, d) => n + d.photos, 0)
  const parEnfant = new Map<string, DossierPhotos[]>()
  for (const d of dedans) {
    const enfant = d.chemin === chemin ? chemin : `${chemin}/${d.chemin.slice(chemin.length + 1).split('/')[0]}`
    parEnfant.set(enfant, [...(parEnfant.get(enfant) ?? []), d])
  }
  return [...parEnfant].map(([enfant, siens]) => {
    const somme = additionner(siens)
    const ici = enfant === chemin
    let bout = enfant
    // Tant que toutes les photos sont sous un même sous-dossier, on y va.
    while (!ici && siens.every(d => d.chemin !== bout)) {
      const suivants = new Set(siens.map(d => d.chemin.slice(bout.length + 1).split('/')[0]))
      if (suivants.size !== 1) break
      bout = `${bout}/${[...suivants][0]}`
    }
    return {
      ...somme, chemin: bout, est_dossier: !ici, poids: somme.photos, pourcent: Math.round((somme.photos * 100) / (total || 1)),
      nom: ici ? 'Photos directement dans ce dossier' : bout.slice(chemin.length + 1).split('/').join(' / '),
    }
  })
}

/** « homes/Tom » pour `smb://nas/homes/Tom`. */
export const libelleEndroit = (chemin: string) => chemin.replace(/^smb:\/\/[^/]+\//, '')

export function filAriane(endroit: string, chemin: string): EtapeFil[] {
  const etapes = [{ libelle: libelleEndroit(endroit), chemin: endroit }]
  for (const m of chemin.slice(endroit.length + 1).split('/').filter(Boolean)) {
    etapes.push({ libelle: m, chemin: `${etapes[etapes.length - 1].chemin}/${m}` })
  }
  return etapes
}

const jour = (iso: string) => iso.split('-').reverse().join('/')
/** Un seul jour : « 14/07/2019 » ; un mois : « 07/2019 » ; sinon les deux mois. */
export function periode(de: string, a: string): string {
  if (de === a) return jour(de)
  const [x, y] = [jour(de).slice(3), jour(a).slice(3)]
  return x === y ? x : `${x} – ${y}`
}

/** Les communes les plus fréquentes : « Quiberon, Vannes… ». */
export function lieuxLisibles(lieux: Record<string, number>, max = 2): string {
  const noms = Object.entries(lieux).sort((x, y) => y[1] - x[1] || x[0].localeCompare(y[0])).map(([nom]) => nom)
  return noms.length > max ? `${noms.slice(0, max).join(', ')}…` : noms.join(', ')
}

export const CHOIX_PHOTOS: Record<ChoixPhotos, string> = {
  thomas: 'Thomas', marie_laure: 'Marie-Laure', commun: 'Photos communes', laisser: 'Laisser ici',
}

/** Sans casse, comme SMB. */
const dansOuSousSansCasse = (chemin: string, racine: string) => {
  const c = chemin.toLowerCase()
  const r = racine.toLowerCase()
  return c === r || c.startsWith(`${r}/`)
}

/** La décision qui vaut pour `chemin` : la sienne, sinon celle du plus proche dossier parent décidé. */
export function decisionDe(chemin: string, decisions: readonly DecisionPhotos[]): DecisionPhotos | null {
  let meilleure: DecisionPhotos | null = null
  for (const d of decisions) {
    if (dansOuSousSansCasse(chemin, d.chemin) && (!meilleure || d.chemin.length > meilleure.chemin.length)) meilleure = d
  }
  return meilleure
}

/** Ce que deviendront les photos : « Thomas › Photos/2024-10 Canada », « Photos communes (étape 4) »… */
export function devenir(d: DecisionPhotos, nomDossier: string): string {
  if (d.choix === 'laisser') return 'Laissées ici'
  const ou = d.mode === 'mois' ? 'par mois' : `« ${nomDossier} »`
  return `${CHOIX_PHOTOS[d.choix]}, ${ou}`
}
