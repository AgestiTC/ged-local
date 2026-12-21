/**
 * Construit les deux fichiers hors ligne qui donnent le nom d'une commune à partir d'une position
 * (backend/donnees/, lus par backend/services/rangement/lieux.py). À relancer une fois par an, à la main :
 *
 *   node scripts/construire-communes.mjs <dossier de téléchargement>
 *
 * Le dossier contient, téléchargés au préalable :
 *   contours.geojson  https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/latest/geojson/communes-100m.geojson
 *   communes.geojson  https://geo.api.gouv.fr/communes?fields=nom,code,population
 *   cities500.txt     https://download.geonames.org/export/dump/cities500.zip
 *
 * communes_fr.bin.gz : 4 octets (taille de l'index, petit-boutiste), l'index JSON
 *   [nom, population, x0, y0, x1, y1, début, fin] (positions en 1/10 000 de degré, début et fin dans la suite), puis
 *   les contours : nombre de polygones, d'anneaux, de points, et les points en différences (entiers zigzag, base 128).
 * villes_monde.tsv.gz : nom, pays en français, latitude, longitude, habitants ; sans la France.
 */
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { gzipSync } from 'node:zlib'

const [source] = process.argv.slice(2)
if (!source) { console.error('Usage : node scripts/construire-communes.mjs <dossier>'); process.exit(1) }
const sortie = join(import.meta.dirname, '..', 'backend', 'donnees')
const lire = f => readFileSync(join(source, f), 'utf8')
const Q = 1e4

const population = new Map(JSON.parse(lire('communes.geojson')).map(c => [c.code, c.population ?? 0]))
const octets = []
const entier = n => {
  let v = n < 0 ? -2 * n - 1 : 2 * n
  while (v > 127) { octets.push((v & 127) | 128); v >>>= 7 }
  octets.push(v)
}
const index = []
for (const { geometry: g, properties: { code, nom } } of JSON.parse(lire('contours.geojson')).features) {
  const polygones = g.type === 'Polygon' ? [g.coordinates] : g.coordinates
  const debut = octets.length
  let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity]
  entier(polygones.length)
  for (const anneaux of polygones) {
    entier(anneaux.length)
    for (const anneau of anneaux) {
      const points = []
      let [x, y] = [0, 0]
      for (const [lon, lat] of anneau) {
        const [a, b] = [Math.round(lon * Q), Math.round(lat * Q)]
        if (points.length && a === x && b === y) continue
        points.push([a - x, b - y]); [x, y] = [a, b]
        x0 = Math.min(x0, a); x1 = Math.max(x1, a); y0 = Math.min(y0, b); y1 = Math.max(y1, b)
      }
      entier(points.length)
      for (const [a, b] of points) { entier(a); entier(b) }
    }
  }
  index.push([nom, population.get(code) ?? 0, x0, y0, x1, y1, debut, octets.length])
}
const entete = Buffer.from(JSON.stringify(index))
const taille = Buffer.alloc(4); taille.writeUInt32LE(entete.length)
const fr = gzipSync(Buffer.concat([taille, entete, Buffer.from(octets)]), { level: 9 })
writeFileSync(join(sortie, 'communes_fr.bin.gz'), fr)

const FRANCE = new Set(['FR', 'GP', 'MQ', 'GF', 'RE', 'YT'])          // déjà dans les contours
const pays = new Intl.DisplayNames('fr', { type: 'region' })
const villes = lire('cities500.txt').split('\n').map(l => l.split('\t'))
  .filter(c => c.length > 8 && !FRANCE.has(c[8]) && !/^PPL(H|Q|W|X)$/.test(c[7]))      // ni lieux disparus, ni quartiers
  .map(c => [c[1], pays.of(c[8]) ?? c[8], (+c[4]).toFixed(3), (+c[5]).toFixed(3), +c[14] || 0].join('\t'))
const monde = gzipSync(villes.join('\n'), { level: 9 })
writeFileSync(join(sortie, 'villes_monde.tsv.gz'), monde)
console.log(`${index.length} communes, ${(fr.length / 1e6).toFixed(1)} Mo ; ${villes.length} villes, ${(monde.length / 1e6).toFixed(1)} Mo`)
