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
export function statutAffiche(m: { statut: StatutMail | null; statut_propose?: StatutMail | null }):
  { statut: StatutMail; propose: boolean } | null {
  if (m.statut) return { statut: m.statut, propose: false }
  if (m.statut_propose) return { statut: m.statut_propose, propose: true }
  return null
}

/** Qui a classé le mail, en clair (survol de la catégorie). */
/** Traitement automatique (étape 1) : libellés des suites prévues (codes de `services/mail/traitement.py`). */
export const ACTIONS_MAIL: Record<string, string> = {
  ranger_piece: 'ranger la pièce jointe', creer_tache: 'créer une tâche', proposer_rdv: 'proposer le rendez-vous',
  preparer_reponse: 'préparer un brouillon de réponse', marquer_traite: 'marquer traité',
  classer_dossier: 'classer dans un dossier',
  supprimer: 'mettre à la corbeille', supprimer_definitivement: 'supprimer définitivement',
  archiver_ged: 'archiver dans la GED',
  desinscrire: 'se désinscrire', marquer_indesirable: 'marquer indésirable (liste noire)',
}
/** Titre exact de la page d'aide du wiki (docs/aide/mails-ecrire-boite.md) : dossiers, corbeille, archivage, désabonnement. */
export const PAGE_AIDE_ECRIRE_BOITE = 'Comment Matothèque range, archive et nettoie votre boîte mail'
export const ETATS_SUITE: Record<string, { label: string; cls: string }> = {
  prevue: { label: 'prévue', cls: 'bg-sky-100 text-sky-800' },
  a_decider: { label: 'à décider', cls: 'bg-amber-100 text-amber-800' },
  en_cours: { label: 'en cours', cls: 'bg-violet-100 text-violet-800' },
  faite: { label: 'faite', cls: 'bg-emerald-100 text-emerald-800' },
  annulee: { label: 'annulée', cls: 'bg-gray-100 text-gray-600' },
}
export const MODES_AUTO: Record<string, string> = {
  eteint: 'éteint', a_blanc: 'à blanc (rien n\'est fait)', actif: 'actif',
}

/** « ranger la pièce jointe · créer une tâche » — pour une info-bulle ou une ligne courte. */
export function resumeSuite(suite: { action: string; libelle?: string; etat: string }[] | undefined): string {
  if (!suite?.length) return ''
  return suite.map(s => `${s.libelle || ACTIONS_MAIL[s.action] || s.action}${s.etat === 'a_decider' ? ' ?' : ''}`).join(' · ')
}

/** Vrai si au moins une suite attend la décision de la personne. */
export function suiteADecider(suite: { etat: string }[] | undefined): boolean {
  return Boolean(suite?.some(s => s.etat === 'a_decider'))
}

export function origineTri(par: string | null | undefined): string {
  return ({ regle: 'règle', ia: 'IA locale', utilisateur: 'vous', ia_echec: "l'IA n'a pas su" } as Record<string, string>)[par ?? ''] ?? ''
}

/** Pastille de l'icône des mails (en-tête) : rien à 0, le nombre jusqu'à 99, puis « 99+ ». */
export function libellePastille(nonLus: number | null | undefined): string {
  const n = Math.floor(Number(nonLus) || 0)
  if (n <= 0) return ''
  return n > 99 ? '99+' : String(n)
}

/** Ce qui remplit les marqueurs d'un modèle de mail (étape 16). */
export interface ValeursModele {
  /** Nom complet de la personne qui écrit. */
  personne: string
  /** Nom (ou adresse) de la personne à qui l'on répond ; vide pour un nouveau mail. */
  expediteur?: string | null
  /** Objet du mail d'origine. */
  objet?: string | null
  maintenant?: Date
}

/** Nom affiché d'un « Camille Durand <c@d.fr> » → « Camille Durand » ; adresse seule → l'adresse. */
export function nomAffiche(de: string | null | undefined): string {
  const t = (de ?? '').trim()
  const m = t.match(/^"?([^"<]*?)"?\s*<[^>]*>$/)
  return (m?.[1] ?? '').trim() || t.replace(/^<|>$/g, '')
}

/** Remplit les marqueurs [[PRENOM]], [[NOM]], [[DATE]], [[EXPEDITEUR]], [[OBJET]] d'un modèle. Un marqueur
 *  sans valeur (pas d'expéditeur pour un nouveau mail) devient vide, et l'espace qui le précède aussi :
 *  « Bonjour [[EXPEDITEUR]], » → « Bonjour, ». PURE. */
export function remplirModele(texte: string, v: ValeursModele): string {
  const personne = v.personne.trim()
  const valeurs: Record<string, string> = {
    PRENOM: personne.split(/\s+/)[0] ?? '',
    NOM: personne,
    DATE: (v.maintenant ?? new Date()).toLocaleDateString('fr-FR'),
    EXPEDITEUR: nomAffiche(v.expediteur),
    OBJET: (v.objet ?? '').replace(/^\s*((re|tr|fw|fwd)\s*:\s*)+/i, '').trim(),
  }
  return texte.replace(/( ?)\[\[([A-Z_]+)\]\]/g, (tout, espace: string, cle: string) => {
    if (!(cle in valeurs)) return tout
    return valeurs[cle] ? espace + valeurs[cle] : ''
  })
}

/** Boîte commune (plan-boite-commune, étape 4) : ce que le droit de la personne permet sur une boîte.
 *  Une boîte sans « proprietaire » est la mienne. Une boîte inconnue (tableau pas encore lu) ne permet
 *  rien d'autre que lire : le serveur refuserait de toute façon. */
export interface PouvoirsBoite { aMoi: boolean; traiter: boolean; envoyer: boolean; proprietaire: string | null; droit: string | null }

export function pouvoirsBoite(b: { droit?: string | null; proprietaire?: string | null } | null | undefined): PouvoirsBoite {
  if (!b) return { aMoi: false, traiter: false, envoyer: false, proprietaire: null, droit: null }
  if (!b.proprietaire) return { aMoi: true, traiter: true, envoyer: true, proprietaire: null, droit: 'proprietaire' }
  return {
    aMoi: false, traiter: b.droit === 'traitement' || b.droit === 'envoi', envoyer: b.droit === 'envoi',
    proprietaire: b.proprietaire, droit: b.droit ?? null,
  }
}
