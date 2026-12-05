import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

// Étape 9 du plan cohérence-structure : une seule carte, une seule modale, un seul formateur de
// tailles, un seul glisser-déposer, et l'écran ne touche plus à apiClient. Ces garde-fous
// empêchent les copies de revenir.
const SRC = join(__dirname, '..', '..')

function fichiers(dossier: string): string[] {
  return readdirSync(dossier).flatMap(nom => {
    const p = join(dossier, nom)
    if (statSync(p).isDirectory()) return nom === '__tests__' ? [] : fichiers(p)
    return /\.tsx?$/.test(nom) ? [p] : []
  })
}
const TOUS = fichiers(SRC)
const rel = (f: string) => relative(SRC, f).split(String.fromCharCode(92)).join('/')
const avec = (re: RegExp, exclure: (r: string) => boolean = () => false) =>
  TOUS.filter(f => !exclure(rel(f)) && re.test(readFileSync(f, 'utf8'))).map(rel)

describe('architecture — étape 9', () => {
  it('aucune fonction de taille recopiée (tout passe par utils/format)', () => {
    expect(avec(/\bfunction (formatBytes|fmtSize|fmtMo|tailleLisible)\b/)).toEqual([])
  })

  it('aucun calcul de taille inline en Ko/Mo/Go hors utils/format', () => {
    expect(avec(/toFixed\(\d\)\}? ?(Ko|Mo|Go|GB|MB)/, r => r === 'utils/format.ts')).toEqual([])
  })

  it('apiClient n\'est importé que par la couche api/', () => {
    expect(avec(/import \{[^}]*\bapiClient\b/, r => r.startsWith('api/'))).toEqual([])
  })

  it('l\'ancien nom DocumentCard a disparu', () => {
    expect(avec(/DocumentCard/)).toEqual([])
  })

  it('le glisser n\'est géré que par le hook (onDragStart / draggable)', () => {
    const fautifs = avec(/onDragStart|onDragOver|onDrop=|\bdraggable\b/, r => r === 'hooks/useGlisserDeposer.ts')
    // Seul reste `draggable={false}` sur une image (empêche de saisir la couverture).
    // PhotoIntervenant (dépôt de FICHIER depuis le bureau) est hors périmètre : ce n'est pas du glisser interne.
    expect(fautifs.filter(r => r !== 'pages/WikiBooksPage.tsx' && r !== 'components/dossiers/PhotoIntervenant.tsx')).toEqual([])
    expect(readFileSync(join(SRC, 'pages/WikiBooksPage.tsx'), 'utf8').match(/draggable/g)).toHaveLength(1)
  })
})
