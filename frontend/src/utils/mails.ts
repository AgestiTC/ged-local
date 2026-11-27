/**
 * Petites règles de l'écran « Mes mails » (plan mails, D2) — isolées ici pour être testées.
 */

export type StatutMail = 'a_traiter' | 'a_repondre' | 'traite'

export const STATUTS_MAIL: Record<StatutMail, { label: string; cls: string }> = {
  a_traiter: { label: 'À traiter', cls: 'bg-amber-100 text-amber-800' },
  a_repondre: { label: 'À répondre', cls: 'bg-sky-100 text-sky-800' },
  traite: { label: 'Traité', cls: 'bg-emerald-100 text-emerald-800' },
}

/** « Traité · Camille » — qui a posé le statut, pour qu'une boîte commune le montre aux autres. */
export function libelleStatut(statut: string | null, par: string | null): string {
  if (!statut || !(statut in STATUTS_MAIL)) return ''
  const base = STATUTS_MAIL[statut as StatutMail].label
  return par ? `${base} · ${par}` : base
}

/** Préfixe « Re: » / « Tr: » sans l'empiler (« Re: Re: Re: … »). */
export function prefixer(objet: string | null, prefixe: 'Re' | 'Tr'): string {
  const o = (objet ?? '').trim()
  const deja = prefixe === 'Re' ? /^re\s*:/i : /^(tr|fwd?)\s*:/i
  return deja.test(o) ? o : `${prefixe}: ${o}`.trim()
}

/** Citation d'un texte (« > » devant chaque ligne), plafonnée pour rester dans une adresse mailto. */
export function citer(texte: string | null, max = 1500): string {
  const t = (texte ?? '').slice(0, max)
  return t.split(/\r?\n/).map(l => `> ${l}`).join('\n')
}

/** Répondre : ouvre la messagerie de l'appareil (l'envoi depuis Matothèque viendra avec le SMTP). */
export function lienRepondre(expediteur: string | null, objet: string | null, texte: string | null): string {
  const corps = texte ? `\n\n${citer(texte)}` : ''
  return `mailto:${encodeURIComponent(expediteur ?? '')}?subject=${encodeURIComponent(prefixer(objet, 'Re'))}`
    + `&body=${encodeURIComponent(corps)}`
}

export function lienTransferer(objet: string | null, de: string, texte: string | null): string {
  const corps = `\n\n---------- Message transféré ----------\nDe : ${de}\nObjet : ${objet ?? ''}\n\n${(texte ?? '').slice(0, 1500)}`
  return `mailto:?subject=${encodeURIComponent(prefixer(objet, 'Tr'))}&body=${encodeURIComponent(corps)}`
}

/** Date courte : l'heure si c'est aujourd'hui, sinon « 24 nov. ». */
export function dateCourte(iso: string | null, maintenant = new Date()): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return d.toDateString() === maintenant.toDateString()
    ? d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
}

/** Lettres d'info masquées de la vue principale (M6, au choix) : mémorisé dans le navigateur, partagé par
 *  la page et la pastille ✉ de l'en-tête. */
const CLE_SANS_LETTRES = 'mats.mails.sansLettres'

export function lettresMasquees(): boolean {
  try { return window.localStorage.getItem(CLE_SANS_LETTRES) === '1' } catch { return false }
}

export function masquerLettres(oui: boolean): void {
  try { window.localStorage.setItem(CLE_SANS_LETTRES, oui ? '1' : '0') } catch { /* navigation privée */ }
}

/** Puces de catégories (M6) : les catégories présentes, la plus fournie d'abord (Prioritaire en tête,
 *  « Non triés » en dernier), avec leur libellé. */
export function pucesCategories(compte: Record<string, number> | undefined): { code: string; label: string; n: number }[] {
  if (!compte) return []
  const rang = (code: string) => (code === 'prioritaire' ? 0 : code === 'sans' ? 2 : 1)
  return Object.entries(compte)
    .filter(([, n]) => n > 0)
    .map(([code, n]) => ({ code, n, label: code === 'sans' ? 'Non triés' : libelleCategorie(code) }))
    .sort((a, b) => rang(a.code) - rang(b.code) || b.n - a.n || a.label.localeCompare(b.label, 'fr'))
}

export function tailleLisible(octets: number | null): string {
  if (!octets) return ''
  if (octets < 1024) return `${octets} o`
  if (octets < 1024 * 1024) return `${Math.round(octets / 1024)} Ko`
  return `${(octets / (1024 * 1024)).toFixed(1).replace('.', ',')} Mo`
}

/** Libellés des catégories de tri (liste fermée D-10 ; plan mails-tri-pj, M3+). */
const CATEGORIES_MAIL: Record<string, string> = {
  lettres_info: "Lettre d'info", information: 'Information', indesirable: 'Indésirable',
  prioritaire: 'Prioritaire', famille: 'Famille', administratif: 'Administratif', factures: 'Factures',
  banque: 'Banque', sante: 'Santé', ecole: 'Crèche / école', commandes: 'Commandes',
  rendez_vous: 'Rendez-vous', supervision: 'Supervision',
}

/** `lettres_info` → « Lettre d'info » ; catégorie inconnue → telle quelle ; rien → ''. */
export function libelleCategorie(categorie: string | null | undefined): string {
  if (!categorie) return ''
  return CATEGORIES_MAIL[categorie] ?? categorie
}

/** Catégories proposées au choix de la personne (M4) : toute la liste fermée sauf « Indésirable » (geste M2). */
export const CHOIX_CATEGORIES: { code: string; label: string }[] = Object.entries(CATEGORIES_MAIL)
  .filter(([code]) => code !== 'indesirable')
  .map(([code, label]) => ({ code, label }))
  .sort((a, b) => a.label.localeCompare(b.label, 'fr'))

/** Statut à AFFICHER (M4) : celui posé à la main, sinon celui proposé, marqué comme tel. */
export function statutAffiche(m: { statut: StatutMail | null; statut_propose?: 'a_traiter' | 'a_repondre' | null }):
  { statut: StatutMail; propose: boolean } | null {
  if (m.statut) return { statut: m.statut, propose: false }
  if (m.statut_propose) return { statut: m.statut_propose, propose: true }
  return null
}

/** Qui a classé le mail, en clair (survol de la catégorie). */
export function origineTri(par: string | null | undefined): string {
  return ({ regle: 'règle', ia: 'IA locale', utilisateur: 'vous', ia_echec: "l'IA n'a pas su" } as Record<string, string>)[par ?? ''] ?? ''
}

/** Pastille de l'icône des mails (en-tête) : rien à 0, le nombre jusqu'à 99, puis « 99+ ». */
export function libellePastille(nonLus: number | null | undefined): string {
  const n = Math.floor(Number(nonLus) || 0)
  if (n <= 0) return ''
  return n > 99 ? '99+' : String(n)
}
