/**
 * Volet de détail d'une page en deux volets (fiche GED, mail ouvert, contact) : sur petit écran il couvre
 * la page. Ce n'est PAS une fenêtre (`Modale`) : même contenu que le volet de droite sur ordinateur, sans fond
 * assombri. À compléter du retour en place au-delà du seuil : `lg:static lg:z-auto`.
 */
export const VOLET_PLEIN_ECRAN = 'fixed inset-0 z-40'
