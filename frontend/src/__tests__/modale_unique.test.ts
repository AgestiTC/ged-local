import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

// 9 bis — une seule modale : tout `fixed inset-0` recopié dans un écran est une modale de plus à
// maintenir (Échap, focus, rôle ARIA…). Seul `Modale.tsx` le porte ; les fichiers ci-dessous sont les
// cas JUSTIFIÉS où `fixed inset-0` n'est PAS une modale. Un nouveau fichier doit passer par `Modale`.
const SRC = join(__dirname, '..')

/** Fichiers autorisés, avec la raison. */
const AUTORISES: Record<string, string> = {
  'components/layout/JobsIndicator.tsx': "voile invisible qui ferme le menu déroulant des tâches (pas une modale)",
  'components/layout/MainLayout.tsx': "fond du tiroir de navigation mobile, piloté par le layout (md:hidden)",
  'components/layout/MenuUtilisateur.tsx': "voile invisible qui ferme le menu du compte sur téléphone (pas une modale)",
  'themes/Frise.tsx': "calque décoratif des particules (neige, confettis), sans clic ni focus : pas une modale",
  'pages/PresentationViewer.tsx': "visionneuse plein écran (reveal.js) et son écran d'attente : pas une fenêtre sur une page",
  'utils/voletPleinEcran.ts': "volet de détail d'une page (fiche, mail, contact), en pleine page sur téléphone : pas une fenêtre",
}

function fichiers(dossier: string): string[] {
  return readdirSync(dossier).flatMap(nom => {
    const p = join(dossier, nom)
    if (statSync(p).isDirectory()) return nom === '__tests__' ? [] : fichiers(p)
    return /\.tsx?$/.test(nom) && !/\.test\.tsx?$/.test(nom) ? [p] : []
  })
}
const rel = (f: string) => relative(SRC, f).split(String.fromCharCode(92)).join('/')

describe('modale unique (9 bis)', () => {
  it('seuls Modale.tsx et les cas justifiés contiennent `fixed inset-0`', () => {
    const trouves = fichiers(SRC)
      .filter(f => /fixed inset-0/.test(readFileSync(f, 'utf8')))
      .map(rel)
      .filter(r => r !== 'components/common/Modale.tsx')
      .sort()
    expect(trouves).toEqual(Object.keys(AUTORISES).sort())
  })
})
