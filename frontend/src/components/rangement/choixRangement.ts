/**
 * Rangement — choisir ce qu'on range (demande de Thomas, 14/11/2026). Fonctions PURES, testées :
 * - limiter le plan et le lot à un dossier de l'emplacement (même règle que `plan.dans_le_dossier`) ;
 * - ne mettre dans le lot que les éléments cochés dans l'aperçu.
 */
import type { OperationLot } from '../../api/inventaire'

/** « /Tom/Factures/ » → « Tom/Factures » ; vide = tout l'emplacement. */
export function normaliserDossier(sous: string): string {
  return sous.replace(/\\/g, '/').trim().replace(/^\/+|\/+$/g, '')
}

/** `chemin` est-il le dossier choisi ou en dessous ? Sans dossier, tout en est. */
export function dansLeDossier(chemin: string, sous: string): boolean {
  const s = normaliserDossier(sous)
  return !s || chemin === s || chemin.startsWith(`${s}/`)
}

/** Les dossiers qu'on peut choisir, tirés des propositions : leurs dossiers parents, sur 2 niveaux. */
export function dossiersProposables(chemins: string[]): string[] {
  const sortie = new Set<string>()
  chemins.forEach(c => {
    const m = c.split('/')
    if (m.length > 1) sortie.add(m[0])
    if (m.length > 2) sortie.add(`${m[0]}/${m[1]}`)
  })
  return [...sortie].sort((a, b) => a.localeCompare(b, 'fr'))
}

/** Ce que le lot contiendra : les propositions cochées (un pack vidé = plusieurs opérations, une case). */
export function selectionLot(operations: OperationLot[], coches: Set<number>): { ids: number[]; nb: number; octets: number } {
  const retenues = operations.filter(o => coches.has(o.proposition_id))
  return {
    ids: [...new Set(retenues.map(o => o.proposition_id))],
    nb: retenues.length,
    octets: retenues.reduce((s, o) => s + o.taille, 0),
  }
}
