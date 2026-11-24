/**
 * Notifications Windows (24/11/2026, demande de Thomas) : une notification de la cloche s'affiche AUSSI
 * dans le centre de notifications du système (Windows), par l'API Notification du navigateur.
 *
 * ⚠️ Cette API n'existe qu'en contexte SÉCURISÉ : par https://ged.tclement.fr oui, par
 * http://192.168.42.83:3003 NON (CLAUDE.md, « Contexte sécurisé »). Pas de repli possible : on le dit.
 * Le choix est propre au navigateur (localStorage), comme l'autorisation qu'il accorde.
 * Fonctions PURES (environnement passé en paramètre) : testées sans navigateur.
 */
import type { NotificationItem } from '../api'

const CLE = 'matotheque.notifications-windows'

export type EtatSysteme = 'actif' | 'inactif' | 'http' | 'absent' | 'refuse'

export interface EnvSysteme {
  securise: boolean
  /** `Notification.permission`, ou null si l'API n'existe pas. */
  permission: NotificationPermission | null
  souhaite: boolean
}

export function souhaite(): boolean {
  try { return localStorage.getItem(CLE) === '1' } catch { return false }
}

export function memoriser(oui: boolean): void {
  try { if (oui) localStorage.setItem(CLE, '1'); else localStorage.removeItem(CLE) } catch { /* stockage refusé */ }
}

export function envActuel(): EnvSysteme {
  const api = typeof window !== 'undefined' && 'Notification' in window
  return {
    securise: typeof window !== 'undefined' && window.isSecureContext,
    permission: api ? Notification.permission : null,
    souhaite: souhaite(),
  }
}

/** Où en sont les notifications Windows. PURE. */
export function etatSysteme(env: EnvSysteme): EtatSysteme {
  if (!env.securise) return 'http'
  if (env.permission === null) return 'absent'
  if (env.permission === 'denied') return 'refuse'
  return env.souhaite && env.permission === 'granted' ? 'actif' : 'inactif'
}

/** Les notifications à annoncer : non lues et jamais vues par cet onglet. PURE. */
export function aAnnoncer(items: NotificationItem[], dejaVues: Set<string>): NotificationItem[] {
  return items.filter(n => !n.lu && !dejaVues.has(n.id))
}

/** Le Markdown d'une notification en texte court pour Windows. PURE. */
export function texteBrut(markdown: string, max = 220): string {
  const t = markdown
    .replace(/\*\*|__|`/g, '')
    .replace(/^\s*(?:>|[-*]|#+)\s*/gm, '')
    .replace(/\n{2,}/g, '\n')
    .trim()
  return t.length > max ? `${t.slice(0, max - 1).trimEnd()}…` : t
}

/** Le titre sans l'emoji de tête (« ✅ », « ⚠️ ») : Windows affiche déjà l'icône du navigateur. PURE. */
export function titreBrut(titre: string): string {
  return titre.replace(/^[^\p{L}\p{N}]+/u, '').trim() || titre
}
