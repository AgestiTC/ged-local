# Recette — ce qui est codé, en prod, et attend l'essai de Thomas

> **État au 23/12/2026 (v1.373.0 en prod).** Points 1 à 6 validés par Thomas le 23/12. Point 11 rouvert le
> 23/12 (anomalies vues sur téléphone, à lister). Points 7 à 10 en attente.
> **26/12/2026** : point 12 (menus par personne) validé par Thomas.
>
> Un point est validé quand toutes ses cases sont cochées. Thomas dit « point N validé » (ou ce qui cloche) ;
> la session met alors à jour ce fichier **et** la ROADMAP.

## 1. lyco / SeedMover — ✅ validé le 23/12/2026
- [x] Faire une recherche dans Matothèque, envoyer un résultat vers `geco.useed`, confirmer la fenêtre de sortie internet.
- [x] Voir le téléchargement apparaître et avancer dans Téléchargements.
- [x] Essayer pause puis reprise, et annuler un transfert.
- [x] Recevoir l'alerte « téléchargement terminé » dans la cloche.

Chemin depuis v1.373.0 : barre du haut › **Téléchargements** › « Chercher un média — lycostorrent ».
ROADMAP : étape 8 du plan [lycostorrent + SeedMover](plan-integration-lycostorrent-seedmover.md) close, plan terminé.

## 2. reMarkable — ✅ validé le 23/12/2026
- [x] Ouvrir trois notes de ta vraie écriture et juger la transcription.
- [x] Vérifier que les passages douteux sont bien marqués « à vérifier ».
- [x] Corriger une note, puis la ranger par la proposition de dossier.
- [x] Ouvrir un PDF annoté : le fond est-il bien calé sous l'écriture ?
- [x] Envoyer un EPUB sur la tablette.

ROADMAP : chantier et étape 9 du plan [reMarkable](plan-remarkable.md) clos.

## 3. PLAUD — ✅ validé le 23/12/2026
- [x] En mode IA GECO, « Transcrire maintenant » sur un enregistrement court : plus de 504.
- [x] « Refaire la transcription » sur l'enregistrement de 81 min : texte sans répétitions.
- [x] Juger « Voix plus claire » sur un vrai enregistrement.
- [x] Sur une vraie réunion : nommer les interlocuteurs, lancer la synthèse, générer le PDF.
- [x] Trier les 31 articles du dossier « Veille PLAUD ».

ROADMAP : connecteur, transcription par IA GECO, fiche de réunion et « Voix plus claire » clos. Restent
ouverts, hors recette : pilotage Bluetooth (en pause), essai de `plaude-hla` sur un PC Linux.

## 4. IA GECO de secours — ✅ validé le 23/12/2026
- [x] PC-GAME éteint, attendre une minute : aucun voyant rouge dans la barre du haut.
- [x] Poser une question dans le chat en « Auto » : la réponse arrive, par GECO.
- [x] PC-GAME rallumé : retour à l'IA locale sans rien toucher.

ROADMAP : étape 6 du plan [bascule automatique](plan-bascule-auto-geco.md) close, plan terminé.

## 5. Accès par personne — ✅ validé le 23/12/2026
- [x] Créer le groupe DSM des enfants et le saisir dans Paramètres › Authentification.
- [x] Paramètres › Utilisateurs › « Ce qu'elle voit » pour Marie-Laure : la liste est juste.
- [x] Marie-Laure se connecte : elle voit ses documents et pas les tiens.
- [x] « Partager avec… » sur une fiche : elle la voit, puis ne la voit plus après retrait.
- [x] Même contrôle avec un compte enfant.

ROADMAP : « Partage & permissions » du plan [accès par dossier](plan-acces-par-dossier.md) clos.

## 6. Rangement homes/Tom — ✅ validé le 23/12/2026
- [x] Sur Home-TOM, « Reprendre les dossiers actuels comme plan ».
- [x] « Limiter au dossier » sur `@@@-trier URGENT`, puis Calculer.
- [x] Valider et ranger d'abord les 9 fichiers isolés, vérifier sur le NAS, essayer « Annuler ».
- [x] Mettre la clé BitLocker trouvée en clair dans Bitwarden.
- [x] Garder le dossier IMB (515 Go) pour la fin.

ROADMAP : étape 10 « Ranger par lots, avec annulation » close. Restent, hors recette : la suite de `homes/Tom` (IMB en dernier) et les renommages à valider.

## 7. Sagas de films
- [ ] Rangement › Plan › Sagas de films › « Chercher les sagas ».
- [ ] Dune est proposée avec tous ses films.
- [ ] « Créer le dossier », valider, ranger : les films sont réunis et Plex les retrouve.

## 8. Sauvegardes chiffrées
- [ ] Paramètres › Maintenance : définir la phrase et la mettre dans Bitwarden.
- [ ] « Chiffrer les sauvegardes », puis lancer une sauvegarde : elle apparaît chiffrée.
- [ ] Demander un essai de restauration sur une base jetable (la phrase se saisit au clavier, jamais dans le chat).

## 9. Connexion et alertes par mail
- [ ] Paramètres › Authentification › 4 : saisir la boîte d'envoi, puis Activer.
- [ ] Confirmer ton adresse par l'icône d'empreinte.
- [ ] Se déconnecter, demander un lien de connexion, le recevoir, entrer avec.
- [ ] Cloche › « Régler mes alertes » : cocher le mail ; le résumé du lendemain arrive, un seul.

## 10. Lecture à voix haute
- [ ] 🔊 sur une réponse du chat : lecture sur HA-JABRA.
- [ ] Même essai sur HA-GOOGLEHOME.
- [ ] 🔊 sur un rapport et dans l'aperçu d'un document.
- [ ] Avec une voix non locale, la confirmation est demandée à chaque lecture.

## 11. Petit écran (téléphone, par `https://ged.tclement.fr`) — 🔴 rouvert le 23/12/2026
Thomas, 23/12 : « il faut tout revérifier car il y a des anomalies, ou étudier la faisabilité d'une
application si plus simple ».

- [ ] Une fiche GED, un mail et un contact s'ouvrent en plein écran avec un retour.
- [ ] Le geste « retour » ferme le volet ouvert sans quitter la page.
- [ ] Agenda : mois en points, semaine en liste.
- [ ] Boutons et listes se touchent sans rater.
- [ ] Quitter un mail en cours d'écriture demande « Abandonner ce mail ? ».

**Contrôle automatique du 23/12** (pile jetable **vide**, écran simulé 390 × 844, 28 pages) :
- aucune page ne déborde en largeur, aucune page en erreur ;
- cibles trop petites au doigt : liens de texte « Comment ça marche ? », « Paramètres », « Doublons › Copies sur
  disque » (16 à 19 px de haut) sur Scans, reMarkable, PLAUD, Rangement, Mails, Réorganiser ; liens de la page
  Administration (16 à 20 px) ; cases à cocher de 20 × 20 px sur Créer et Apparence ; champ de seuil de 16 px sur
  Doublons ;
- texte de moins de 11,5 px : Agenda (7 éléments), Créer (3), Wiki (1).

**Limite de ce contrôle** : base vide, sans compte connecté. Il ne dit rien des écrans remplis (liste de mails,
fiche GED, contact, agenda chargé), là où Thomas a vu ses anomalies. **À faire** : Thomas liste les anomalies
(page, geste, ce qui se passe) ; contrôle avec des données fictives ; puis décision « corriger le site » ou
« application » (étude à écrire).

**Passe du 24/12/2026 (v1.388.0)** — pile jetable **remplie** (boîte mail du banc : six mails, dossiers du serveur,
corbeille, une facture dans la GED), écran 390 × 844 tactile, 27 routes plus un mail ouvert et une fiche GED :
- corrigé : les cibles trop petites du 23/12 (liens texte à 32 px de zone touchée, cases hors étiquette à 24 px,
  curseurs à 40 px), les textes sous 12 px (remontés à 12 px, sauf pastilles), l'en-tête sur deux lignes dès
  qu'un service est en panne (libellé masqué sur téléphone, bascule IA LOCAL / GECO dans le menu du compte), le
  volet Dossiers des mails qui repoussait la liste sous le pli (fermé par défaut sur téléphone) ;
- après correction : aucune cible sous 24 px, aucun texte sous 11,5 px, aucun débordement, en-tête à 49 px partout ;
- non couvert : agenda chargé et contacts (vides dans le banc). **Reste à Thomas** la liste de ses anomalies.

## 12. Menus par personne (v1.411.0) — ✅ validé le 26/12/2026
Par l'adresse **http://192.168.42.83:3003** (route HTTP, celle où un défaut se voit), avec le compte de
Marie-Laure. Aide : page wiki 292 « Qui voit quoi : accès et partage », section « Fermer des menus ».

- [x] Paramètres › Utilisateurs › « Ce qu'elle voit » › **Menus et outils** : fermer **Scans** et **Liens**.
      La liste affiche « 2 menus fermés ».
- [x] Marie-Laure recharge : Scans et Liens ont disparu de son menu ; `/scans` affiche « Ce menu n'est pas
      ouvert pour vous » ; la fiche d'un document n'a plus « Documents liés ».
- [x] Fermer **Tâches** : le ☕ briefing disparaît de sa barre du haut, et le bouton « Tâche » d'un mail aussi.
- [x] Tout rouvrir : après rechargement, tout revient, sans qu'elle se reconnecte.
- [x] Le journal d'activité montre chaque changement, avec votre nom.

ROADMAP : « Menus et outils par personne » ([plan](plan-menus-par-personne.md)) clos quand ce point est validé.

## Rappel, hors de cette liste
- Partages & droits : relancer « Proposer », décider volet par volet, ouvrir Sorties.
- Paramètres › Services & modèles IA : « Choisi par l'AIGUILLEUR » sur **Enrichissement (indexation)** et
  **Plan de classement (Rangement, scans)**.
- Mails : passer les interrupteurs « écrire dans la boîte » en **à blanc** une semaine, puis **Actif** catégorie par
  catégorie (plans [plan-mails-traitement-automatique.md](plan-mails-traitement-automatique.md) et
  [plan-mails-ecrire-boite.md](plan-mails-ecrire-boite.md), tous deux livrés).
