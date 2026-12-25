/**
 * Liste de pièces collée dans l'assistant Rapports (« depuis une liste »)
 * =======================================================================
 * Une pièce par ligne. Même nettoyage que le serveur (`routers/assistant.lignes_liste`) pour que le
 * bouton se grise au bon moment : puces et numéros retirés, blancs réduits, vides et doublons écartés.
 */
export const MAX_PIECES_LISTE = 20

export function lignesPieces(texte: string): string[] {
  const vues = new Set<string>()
  const pieces: string[] = []
  for (const brute of texte.split(/\r?\n/)) {
    const ligne = brute.replace(/^\s*(?:[-•*·]|\d{1,2}[.)])\s*/, '').split(/\s+/).filter(Boolean).join(' ')
    if (!ligne || vues.has(ligne.toLowerCase())) continue
    vues.add(ligne.toLowerCase())
    pieces.push(ligne)
    if (pieces.length >= MAX_PIECES_LISTE) break
  }
  return pieces
}
