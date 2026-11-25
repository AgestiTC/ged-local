/**
 * courrier — préparer le texte rédigé pour la messagerie (tuile « Courrier / mail », 25/11/2026).
 *
 * « Ouvrir dans ma messagerie » passe par un lien `mailto:` : rien n'est envoyé par Matothèque, la
 * messagerie de l'utilisateur s'ouvre avec l'objet et le corps préremplis. Le texte de l'IA est en
 * Markdown, et sa première ligne est souvent « Objet : … » : on la sort du corps pour en faire
 * l'objet du mail, et on retire la mise en forme qu'une messagerie afficherait telle quelle.
 */

/** Le Markdown d'un courrier ramené à du texte simple (gras, titres, citations, listes à puces). */
export function texteBrut(markdown: string): string {
  return markdown
    .split('\n')
    .map(l => l
      .replace(/^#{1,6}\s+/, '')
      .replace(/^>\s?/, '')
      .replace(/^[*-]\s+/, '- ')
      .replace(/\*\*(.+?)\*\*/g, '$1')
      .replace(/__(.+?)__/g, '$1')
      .replace(/`([^`]*)`/g, '$1'))
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

const LIGNE_OBJET = /^\s*(?:\*\*)?objet\s*(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.+?)\s*(?:\*\*)?\s*$/i

/** Objet et corps d'un mail rédigé. L'objet saisi sert si le texte n'en porte pas. */
export function partiesMail(markdown: string, objetSaisi = ''): { objet: string; corps: string } {
  const lignes = markdown.split('\n')
  const i = lignes.findIndex(l => l.trim() !== '')
  const m = i >= 0 ? LIGNE_OBJET.exec(lignes[i]) : null
  if (m) {
    return { objet: texteBrut(m[1]), corps: texteBrut(lignes.slice(i + 1).join('\n')) }
  }
  return { objet: objetSaisi.trim(), corps: texteBrut(markdown) }
}

/** Lien `mailto:` (destinataire laissé vide : l'utilisateur le choisit dans sa messagerie). */
export function lienMailto(markdown: string, objetSaisi = ''): string {
  const { objet, corps } = partiesMail(markdown, objetSaisi)
  const params = [objet && `subject=${encodeURIComponent(objet)}`, corps && `body=${encodeURIComponent(corps)}`]
    .filter(Boolean)
    .join('&')
  return `mailto:${params ? `?${params}` : ''}`
}
