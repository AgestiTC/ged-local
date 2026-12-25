/**
 * BoutonOuvrirLyco — « Ouvrir lycostorrent », le pendant d'« Ouvrir SeedMover »
 * ============================================================================
 * Dans l'en-tête des onglets lycostorrent de la page Téléchargements : ouvre dans un nouvel onglet
 * l'adresse réglée dans Paramètres (racine, ou une page précise comme /veille/). Rien n'est montré
 * tant que l'adresse n'est pas lue ou que lycostorrent n'est pas réglé ; une adresse qui n'est pas
 * une URL web nue (identifiants, query, fragment) ne donne aucun lien cliquable.
 */
import { ExternalLink } from 'lucide-react'
import { mediasApi } from '../../api/medias'
import { URL_WEB, useChargement } from './EnvoiClient'

/** Adresse d'une page de lycostorrent : seulement si l'adresse réglée n'a ni identifiants, ni query, ni fragment. */
export function lienLyco(url: string | undefined, chemin = '/'): string | null {
  if (!url) return null
  try {
    const u = new URL(url)
    if (!URL_WEB.test(u.href) || u.username || u.password || u.search || u.hash) return null
    return new URL(chemin, u).href
  } catch { return null }
}

export default function BoutonOuvrirLyco({ chemin = '/' }: { chemin?: string }) {
  const reglage = useChargement(() => mediasApi.reglages(), [])
  const reglages = reglage.donnees?.reglages
  if (!reglages) return null                                   // pas encore lu, ou lycostorrent non réglé
  const lien = lienLyco(reglages.url, chemin)
  return lien
    ? <a href={lien} target="_blank" rel="noopener noreferrer"
        className="flex items-center gap-1.5 text-sm px-3 py-1.5 rounded-lg border border-gray-300 hover:bg-gray-50">
        <ExternalLink size={14} /> Ouvrir lycostorrent</a>
    : <span className="text-xs text-gray-400">Adresse de lycostorrent inconnue</span>
}
