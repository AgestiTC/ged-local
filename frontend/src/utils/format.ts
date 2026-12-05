/**
 * Mise en forme partagée des tailles (étape 9 du plan cohérence-structure) : une seule fonction
 * remplace la quinzaine de formatBytes / fmtSize / tailleLisible qui se recopiaient d'un écran à l'autre.
 *  - base 1024 pour les fichiers (comme l'explorateur Windows), base 1000 pour les modèles IA ;
 *  - virgule décimale, une décimale, « ,0 » retiré : « 1,5 Ko », « 5 Mo ».
 */

const UNITES = ['o', 'Ko', 'Mo', 'Go', 'To', 'Po']

export interface OptionsOctets {
  /** Texte rendu quand la valeur est absente ou non numérique (défaut « — »). */
  absent?: string
  /** 1024 (fichiers, défaut) ou 1000 (taille des modèles IA). */
  base?: 1000 | 1024
}

export function formatOctets(octets?: number | null, { absent = '—', base = 1024 }: OptionsOctets = {}): string {
  if (octets === null || octets === undefined || !Number.isFinite(octets)) return absent
  let valeur = octets
  let unite = 0
  while (valeur >= base && unite < UNITES.length - 1) {
    valeur /= base
    unite += 1
  }
  if (unite === 0) return `${Math.trunc(valeur)} o`
  let texte = valeur.toFixed(1).replace('.', ',')
  if (texte.endsWith(',0')) texte = texte.slice(0, -2)
  return `${texte} ${UNITES[unite]}`
}
