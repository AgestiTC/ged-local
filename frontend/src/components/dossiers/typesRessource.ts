/**
 * Libellé + icône par type de ressource de Dossier — partagé par la page d'un dossier et par la
 * carte « Dans vos dossiers » de la recherche GED. Un type inconnu (ajouté côté backend) retombe
 * sur « lien ».
 */
import {
  BookOpen, Clapperboard, FlaskConical, Film, Globe, Link as LinkIcon, Newspaper, Podcast, ScrollText, Sparkles,
  Tv, Users, Video, Youtube,
} from 'lucide-react'

export const TYPE_META: Record<string, { label: string; Icon: typeof Podcast }> = {
  podcast: { label: 'Podcast', Icon: Podcast },
  chaine: { label: 'Chaîne', Icon: Youtube },
  video: { label: 'Vidéo', Icon: Video },
  documentaire: { label: 'Documentaire', Icon: Clapperboard },
  emission: { label: 'Émission', Icon: Tv },
  film: { label: 'Film', Icon: Film },
  serie: { label: 'Série', Icon: Tv },
  livre: { label: 'Livre', Icon: BookOpen },
  bd: { label: 'BD', Icon: BookOpen },
  article: { label: 'Article', Icon: Newspaper },
  etude: { label: 'Étude', Icon: FlaskConical },
  rapport: { label: 'Rapport', Icon: ScrollText },
  association: { label: 'Association', Icon: Users },
  site: { label: 'Site', Icon: Globe },
  prompt: { label: 'Prompt IA', Icon: Sparkles },
}

export const meta = (type: string) => TYPE_META[type] ?? { label: type, Icon: LinkIcon }
