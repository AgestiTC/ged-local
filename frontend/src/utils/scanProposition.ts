/**
 * Proposition de rangement d'un scan par l'IA — mise en forme (plan scans, phase 5.4)
 * ====================================================================================
 * Fonctions PURES : ce que la carte d'un scan affiche de la proposition de l'IA locale ou de GECO.
 * Aucune ne décide de ranger : le rangement reste un clic de l'utilisateur.
 */
import type { ScanItem, ScanPropositionIA } from '../api'

/** `smb://nas/Documents/Factures/2026/Énergie` → `Documents/Factures/2026/Énergie` (l'hôte n'apprend rien). */
export function cheminCourt(chemin: string | null | undefined): string {
  if (!chemin) return ''
  const m = /^smb:\/\/[^/]+\/(.*)$/.exec(chemin)
  return (m ? m[1] : chemin).replace(/\/+$/, '')
}

/** 0,86 → « 86 % ». */
export function pourcent(confiance: number | null | undefined): string {
  return `${Math.round(Math.max(0, Math.min(1, confiance ?? 0)) * 100)} %`
}

/** `2026-11-12` → `12/11/2026` ; autre chose → tel quel. */
export function dateFr(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso ?? '')
  return m ? `${m[3]}/${m[2]}/${m[1]}` : (iso ?? '')
}

/** « Facture · EDF · 12/11/2026 · électricité octobre » — ce que l'IA a reconnu, champs vides omis. */
export function texteReconnaissance(p: ScanPropositionIA | null | undefined): string {
  if (!p) return ''
  const r = p.reconnaissance
  return [r.type, r.emetteur, r.date ? dateFr(r.date) : null, r.objet].filter(Boolean).join(' · ')
}

/** Les deux IA proposent-elles le même rangement (même profil, même dossier) ? */
export function memeAvis(a: ScanPropositionIA | null | undefined, b: ScanPropositionIA | null | undefined): boolean {
  return !!(a && b && a.profil_id && a.profil_id === b.profil_id && a.destination === b.destination)
}

/** La proposition peut-elle être confirmée telle quelle (profil + dossier connus) ? */
export function confirmable(p: ScanPropositionIA | null | undefined): boolean {
  return !!(p && p.profil_id && p.destination)
}

/** Scans dont la proposition locale est « sûre » (≥ seuil) et encore à ranger. */
export function scansSurs(items: ScanItem[]): ScanItem[] {
  // Un re-scan probable n'est jamais rangé en groupe (le serveur l'exclut aussi).
  return items.filter(i => i.statut === 'indexe' && i.proposition_sure && !i.proposition_ia?.doublon
    && confirmable(i.proposition_ia?.local))
}

/**
 * Refus « consentement requis » du second avis GECO (409, scan sensible) : rend l'avertissement du
 * serveur à montrer à l'utilisateur, ou null si l'erreur est d'une autre nature.
 */
export function consentementRequis(e: unknown): string | null {
  const r = (e as { response?: { status?: number; data?: { detail?: unknown } } } | null)?.response
  const d = r?.data?.detail as { code?: string; message?: string } | undefined
  return r?.status === 409 && d && typeof d === 'object' && d.code === 'consentement_requis'
    ? (d.message || 'Ce scan est sensible : son envoi à GECO demande votre accord.')
    : null
}

/** Lien « Créer ce profil » : Paramètres › Scanners & profils, formulaire pré-rempli (jamais enregistré seul). */
export function lienNouveauProfil(np: { nom: string; destination: string | null }): string {
  const q = new URLSearchParams({ section: 'set-sources', sous: 'scanners', nouveauProfil: np.nom })
  if (np.destination) q.set('destination', np.destination)
  return `/settings?${q.toString()}`
}

/** L'IA locale est-elle encore en train de lire ce scan (indexé, pas encore de proposition) ? */
export function enAttenteIA(it: ScanItem): boolean {
  return it.statut === 'indexe' && !!it.document && !it.proposition_ia?.local
}
