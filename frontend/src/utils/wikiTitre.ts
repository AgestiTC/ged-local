/**
 * « Une page porte déjà ce titre » (fenêtre Publier sur le wiki, 25/12/2026).
 * Le serveur compare les titres casse et espaces ignorés ; ici, seulement ce que la fenêtre en dit.
 */
export interface VerificationTitre {
  verifie: boolean
  motif: string | null
  existe: boolean
  pages: { id: number; titre: string; livre: string | null; url: string }[]
}

/** Ce qu'il faut montrer sous le champ Titre : rien, un doublon à signaler, ou « pas pu vérifier ». */
export function alerteTitre(v: VerificationTitre | null): { niveau: 'doublon' | 'inconnu'; texte: string } | null {
  if (!v) return null
  if (!v.verifie) return v.motif ? { niveau: 'inconnu', texte: `Titre non vérifié (${v.motif})` } : null
  if (!v.existe || v.pages.length === 0) return null
  const n = v.pages.length
  return {
    niveau: 'doublon',
    texte: n === 1
      ? `Une page porte déjà ce titre${v.pages[0].livre ? ` dans « ${v.pages[0].livre} »` : ''}.`
      : `${n} pages portent déjà ce titre.`,
  }
}

/** Un document qu'on peut publier depuis sa fiche : son texte est extrait (pas un média catalogué,
 *  pas en attente ni en erreur). Le serveur refuse de toute façon un document sans texte (400). */
export function peutPublierAuWiki(statut: string | null | undefined): boolean {
  return statut === 'extracted' || statut === 'enriched'
}

/** Titre proposé depuis un nom de fichier : sans l'extension (« Notice four.pdf » → « Notice four »). */
export function nomSansExtension(nom: string | null | undefined): string {
  return (nom ?? '').replace(/\.[A-Za-z0-9]{1,5}$/, '').trim()
}

/** Une page du wiki n'est pas son propre doublon : en mise à jour, la page du document est écartée. */
export function sansSaPage(v: VerificationTitre | null, pageId: number | null | undefined): VerificationTitre | null {
  if (!v || pageId == null) return v
  const pages = v.pages.filter(p => p.id !== pageId)
  return { ...v, pages, existe: pages.length > 0 }
}

/** Dernier emplacement de publication, retenu par navigateur (« livre par défaut »). */
export const CLE_DERNIERE_CIBLE = 'wiki:derniere-cible'

/** L'emplacement à pré-sélectionner : le dernier utilisé s'il existe encore parmi les options. */
export function cibleParDefaut(derniere: string | null, options: { value: string }[]): string {
  return derniere && options.some(o => o.value === derniere) ? derniere : ''
}
