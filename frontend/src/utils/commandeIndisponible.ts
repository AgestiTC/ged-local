/**
 * Une commande qui manque de donnée reste VISIBLE, grisée, et dit ce qui lui manque (leçon v1.84.3 :
 * le bouton « Diffuser », écrit `r.flux_url && <bouton/>`, n'est jamais apparu — cherché en vain).
 * Ces textes servent de `title` aux boutons désactivés ; on les garde ici pour qu'ils restent les mêmes
 * d'un écran à l'autre.
 */

/** « Explorer un dossier » sans aucune source de fichiers déclarée. */
export const SANS_SOURCE =
  'Aucune source de fichiers : ajoute-en une dans Paramètres › Sources de fichiers pour explorer ses dossiers.'

/** « Valider » une proposition de rangement qui n'a pas de destination. */
export const SANS_DESTINATION =
  "Aucune destination proposée : choisis-la dans « Plutôt vers », c'est ce qui la valide."
