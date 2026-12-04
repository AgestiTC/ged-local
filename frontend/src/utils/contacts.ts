/**
 * Petites règles de l'écran Contacts (plan mails/agenda, D4) — isolées ici pour être testées.
 */

/** « Alice Exemple » → « AE » ; « crèche » → « C ». */
export function initiales(nom: string | null | undefined): string {
  const mots = (nom ?? '').trim().split(/[\s\-_.@]+/).filter(Boolean)
  if (!mots.length) return '?'
  const lettres = mots.length === 1 ? mots[0].slice(0, 1) : mots[0].slice(0, 1) + mots[mots.length - 1].slice(0, 1)
  return lettres.toUpperCase()
}

/** Lien d'appel : chiffres et « + » seulement. */
export function lienTel(numero: string): string {
  return `tel:${numero.replace(/[^\d+]/g, '')}`
}

/** Saisie « une valeur par ligne » → liste propre (lignes vides et doublons retirés). */
export function lignes(texte: string): string[] {
  const vus = new Set<string>()
  const sortie: string[] = []
  for (const brut of texte.split(/\r?\n/)) {
    const v = brut.trim()
    const cle = v.toLowerCase()
    if (v && !vus.has(cle)) { vus.add(cle); sortie.push(v) }
  }
  return sortie
}

/** Couleur stable d'un avatar, d'après le nom (même nom → même couleur). */
const COULEURS = ['bg-sky-100 text-sky-800', 'bg-emerald-100 text-emerald-800', 'bg-amber-100 text-amber-800',
  'bg-rose-100 text-rose-800', 'bg-violet-100 text-violet-800', 'bg-teal-100 text-teal-800']

export function couleurAvatar(nom: string | null | undefined): string {
  let h = 0
  for (const c of nom ?? '') h = (h * 31 + c.charCodeAt(0)) >>> 0
  return COULEURS[h % COULEURS.length]
}

/** Le détail court d'une ligne de la liste : organisation, sinon premier e-mail, sinon téléphone. */
export function sousTitre(c: { organisation: string | null; emails: string[]; telephones: string[] }): string {
  return c.organisation || c.emails[0] || c.telephones[0] || ''
}

/** Fiche pré-remplie depuis un participant (ou un intervenant Nounou) : « Alix Martin » → prénom Alix, nom Martin. */
export function champsDepuisInvitation(nom: string | null, email: string | null, telephone: string | null = null): {
  prenom: string; nom: string; emails: string; telephones: string
} {
  const n = (nom || '').trim().replace(/\s+/g, ' ')
  const espace = n.indexOf(' ')
  return {
    prenom: espace > 0 ? n.slice(0, espace) : n,
    nom: espace > 0 ? n.slice(espace + 1) : '',
    emails: (email || '').trim(),
    telephones: (telephone || '').trim(),
  }
}

/** Lien « Ajouter aux contacts » : une fiche NOUVELLE pré-remplie (nom, e-mail, téléphone) dans l'écran Contacts. */
export function lienNouveauContact(p: { nom: string | null; email?: string | null; telephone?: string | null }): string {
  const q = new URLSearchParams({ nouveau: '1' })
  if (p.nom?.trim()) q.set('nom', p.nom.trim())
  if (p.email?.trim()) q.set('email', p.email.trim())
  if (p.telephone?.trim()) q.set('telephone', p.telephone.trim())
  return `/contacts?${q}`
}
