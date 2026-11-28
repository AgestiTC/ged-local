/**
 * Rangement — choisir ce qu'on range (demande de Thomas, 14/11/2026). Fonctions PURES, testées :
 * - limiter le plan et le lot à un dossier de l'emplacement (même règle que `plan.dans_le_dossier`) ;
 * - ne mettre dans le lot que les éléments cochés dans l'aperçu.
 */
import type { EmplacementInventaire, OperationLot, PlanProposition } from '../../api/inventaire'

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

// --------------------------------------------------------------------------- //
// Saisie du dossier (24/11/2026) : « serie/ncis » donnait 0 proposition — la    //
// comparaison suivait la casse, et la liste ne connaissait que les dossiers     //
// qui avaient déjà des propositions. On propose les VRAIS dossiers, à la frappe. //
// --------------------------------------------------------------------------- //

/** Forme de comparaison d'un nom : sans casse ni accents. */
export function cleNom(nom: string): string {
  return nom.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
}

/** « Series/nc » → parents `['Series']`, fragment `nc` ; « Series/ » → fragment vide. */
export function decouperSaisie(saisie: string): { parents: string[]; fragment: string } {
  const morceaux = saisie.replace(/\\/g, '/').replace(/^\s*\/+/, '').split('/')
  const fragment = morceaux.pop() ?? ''
  return { parents: morceaux.map(m => m.trim()).filter(Boolean), fragment: fragment.trim() }
}

/** Le vrai nom d'un morceau saisi parmi `noms` : égal sans casse ni accents, sinon le plus court de ceux
 * qui commencent par lui (« serie » → « Series » plutôt que « Séries-anciennes ») ; null si aucun, ou si
 * deux candidats aussi courts l'un que l'autre restent en lice (ambigu). */
export function nomReel(saisi: string, noms: string[]): string | null {
  const c = cleNom(saisi.trim())
  if (!c) return null
  const egal = noms.find(n => cleNom(n) === c)
  if (egal) return egal
  const debut = noms.filter(n => cleNom(n).startsWith(c)).sort((a, b) => a.length - b.length)
  if (debut.length === 0 || (debut.length > 1 && debut[1].length === debut[0].length)) return null
  return debut[0]
}

/** Suggestions : les noms qui contiennent le fragment (casse et accents ignorés), ceux qui commencent
 * par lui d'abord, puis l'ordre alphabétique. */
export function filtrerNoms(noms: string[], fragment: string, max = 12): string[] {
  const c = cleNom(fragment)
  return noms
    .filter(n => cleNom(n).includes(c))
    .sort((a, b) => Number(!cleNom(a).startsWith(c)) - Number(!cleNom(b).startsWith(c)) || a.localeCompare(b, 'fr'))
    .slice(0, max)
}

/** Le chemin réel d'une suite de morceaux saisis, niveau par niveau (`lister(parent)` rend les
 * sous-dossiers réels de `parent`, '' = racine) ; null dès qu'un niveau est introuvable. */
export async function resoudreChemin(morceaux: string[], lister: (parent: string) => Promise<string[]>): Promise<string | null> {
  let chemin = ''
  for (const m of morceaux) {
    const reel = nomReel(m, await lister(chemin))
    if (reel === null) return null
    chemin = chemin ? `${chemin}/${reel}` : reel
  }
  return chemin
}

/** Lien vers Rangement › Plan de classement, emplacement et dossier déjà choisis. */
export function lienPlan(emplacementId: number, chemin: string): string {
  const p = new URLSearchParams({ onglet: 'plan', emplacement: String(emplacementId) })
  const dossier = normaliserDossier(chemin)
  if (dossier) p.set('sous', dossier)
  return `/rangement?${p.toString()}`
}

// --------------------------------------------------------------------------- //
// « Ranger dans » (Carte, 28/11/2026) : Zootopie était « bien placé » dans DVD, //
// alors que c'est un dessin animé. Un menu par ligne valide la destination     //
// choisie ; le déplacement reste fait par un lot (aperçu, annulation).         //
// --------------------------------------------------------------------------- //

/** Valeur du menu qui veut dire « laisser l'élément où il est ». */
export const LAISSER_ICI = '__ici__'

/** Le dossier où l'élément se trouve (« DVD » pour « DVD/Zootopie… ») ; '' à la racine. */
export function dossierActuel(chemin: string): string {
  const i = chemin.lastIndexOf('/')
  return i < 0 ? '' : chemin.slice(0, i)
}

/** Ce que le menu affiche : la destination DÉCIDÉE, « laisser ici », ou rien (« choisir… ») tant que la
 * proposition n'est pas tranchée — sinon on ne pourrait pas l'accepter (choisir la valeur affichée ne
 * déclenche rien). */
export function valeurRangerDans(p: Pick<PlanProposition, 'statut' | 'destination'>): string {
  if (p.statut === 'refusee' || p.statut === 'en_place') return LAISSER_ICI
  return p.statut === 'validee' ? (p.destination ?? '') : ''
}

/** La décision à envoyer pour un choix du menu ; null quand rien ne change. Choisir la destination déjà
 * proposée la VALIDE telle quelle (elle peut viser un sous-dossier, ex. une saison) ; un autre dossier
 * du plan la corrige. */
export function decisionRangerDans(p: Pick<PlanProposition, 'statut' | 'destination' | 'chemin'>, valeur: string):
  { statut: 'validee' | 'refusee'; destination?: string } | null {
  if (!valeur || valeur === valeurRangerDans(p)) return null
  if (valeur === LAISSER_ICI) return { statut: 'refusee' }
  if (p.statut === 'en_place' && valeur === dossierActuel(p.chemin)) return null
  if (valeur === p.destination) return p.statut === 'validee' ? null : { statut: 'validee' }
  return { statut: 'validee', destination: valeur }
}

/** Les choix du menu : les dossiers du plan, plus la destination proposée si elle n'en est pas un
 * (la corbeille a son entrée à elle, à part). */
export function choixRangerDans(destination: string | null, noeuds: string[]): string[] {
  const liste = [...noeuds].sort((a, b) => a.localeCompare(b, 'fr'))
  return destination && !liste.includes(destination) && !estSuppression(destination) ? [destination, ...liste] : liste
}

// --------------------------------------------------------------------------- //
// « Supprimer » = corbeille du NAS (option A, 28/11/2026). Même règle que       //
// `services/rangement/corbeille.py` : rien n'est effacé, un lot range dans      //
// `#recycle`, et seulement depuis un emplacement à la racine de son partage.    //
// --------------------------------------------------------------------------- //

/** Destination réservée « à supprimer » (le dossier de la corbeille DSM du partage). */
export const CORBEILLE = '#recycle'

/** Au-delà, on retape le nom de l'élément pour confirmer sa suppression (Thomas, 28/11/2026). */
export const SEUIL_CONFIRMATION_OCTETS = 10 * 1024 ** 3

export function estSuppression(destination: string | null | undefined): boolean {
  return (destination ?? '').replace(/^\/+|\/+$/g, '') === CORBEILLE
}

/** Pourquoi cet emplacement ne peut pas supprimer ; null s'il le peut. */
export function corbeilleRefusee(e: Pick<EmplacementInventaire, 'source' | 'sous_dossier'> | null | undefined): string | null {
  if (!e) return 'Emplacement inconnu.'
  if (e.source === 'smb') {
    const sous = (e.sous_dossier ?? '/').replace(/^\/+|\/+$/g, '')
    return sous ? `La corbeille du NAS est à la racine du partage, hors de cet emplacement (dossier « ${sous} »).` : null
  }
  return e.source === 'serveur' ? null : 'Seul un emplacement du NAS peut mettre à la corbeille.'
}

/** Les suppressions cochées assez grosses pour demander de retaper leur nom. */
export function suppressionsAConfirmer(operations: OperationLot[], coches: Set<number>): OperationLot[] {
  return operations.filter(o => o.suppression && coches.has(o.proposition_id) && o.taille > SEUIL_CONFIRMATION_OCTETS)
}

/** Le nom à retaper : le dernier morceau du chemin (« DVD/Zootopie.mkv » → « Zootopie.mkv »). */
export function nomAConfirmer(source: string): string {
  return source.split('/').filter(Boolean).pop() ?? source
}
