/**
 * Notifications Windows (24/11/2026) : quand elles sont possibles (HTTPS seulement), lesquelles annoncer,
 * et le texte court envoyé au système. Fonctions pures, données fictives.
 */
import { describe, expect, it } from 'vitest'
import { aAnnoncer, etatSysteme, texteBrut, titreBrut } from '../../utils/notificationsSysteme'
import type { NotificationItem } from '../../api'

const notif = (id: string, lu = false) =>
  ({ id, type: 't', titre: 'x', contenu: '', lu, lien: null, periode_debut: null, periode_fin: null, created_at: null }) as NotificationItem

describe('notifications Windows', () => {
  it('ne marchent que par HTTPS, et une fois autorisées ET choisies', () => {
    expect(etatSysteme({ securise: false, permission: 'granted', souhaite: true })).toBe('http')
    expect(etatSysteme({ securise: true, permission: null, souhaite: true })).toBe('absent')
    expect(etatSysteme({ securise: true, permission: 'denied', souhaite: true })).toBe('refuse')
    expect(etatSysteme({ securise: true, permission: 'granted', souhaite: false })).toBe('inactif')
    expect(etatSysteme({ securise: true, permission: 'default', souhaite: true })).toBe('inactif')
    expect(etatSysteme({ securise: true, permission: 'granted', souhaite: true })).toBe('actif')
  })

  it("n'annoncent que les non lues jamais vues", () => {
    expect(aAnnoncer([notif('a'), notif('b', true), notif('c')], new Set(['a'])).map(n => n.id)).toEqual(['c'])
  })

  it('envoient un texte court, sans Markdown', () => {
    const md = "**Lot du 24/11** (Médiathèque) : rangé.\n\n487 déplacé(s) · 675,2 Go\n\n- **Depuis** : `Series/NCIS/NCIS`\n- **Vers** : `Series/NCIS`"
    expect(texteBrut(md)).toBe('Lot du 24/11 (Médiathèque) : rangé.\n487 déplacé(s) · 675,2 Go\nDepuis : Series/NCIS/NCIS\nVers : Series/NCIS')
    expect(texteBrut('a'.repeat(300), 10)).toBe('aaaaaaaaa…')
    expect(titreBrut("✅ Rangement d'un lot : rangé")).toBe("Rangement d'un lot : rangé")
    expect(titreBrut('⚠️ Scan : échec')).toBe('Scan : échec')
  })
})
