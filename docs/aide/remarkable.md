# Les notes de la tablette reMarkable

> **À publier dans le wiki** : livre *Matothèque › Utilisation*, sous ce titre exact. Texte rédigé le
> 13/12/2026 pour la v1.323.0, complété pour la v1.324.0 (pages « à vérifier »)
> et la v1.330.1 (accès SSH par le Wi-Fi).

La page **REMARKABLE** (menu Documents, réservée à l'administrateur) montre les notes de la tablette, leur
écriture à gauche et leur texte à droite. L'IA locale lit l'écriture ; vous corrigez, puis vous rangez.
**Rien ne passe par Internet et rien n'est jamais écrit sur la tablette.**

## Connecter la tablette (une fois)

1. Sur la reMarkable 2 : **Réglages › Aide › Copyrights et licences**. En bas de la page « GPLv3 Compliance »
   s'affichent l'adresse (`192.168.…`) et le mot de passe.
2. Ouvrez l'accès par le Wi-Fi : il est coupé d'origine sur les versions récentes de la tablette (au-delà de la 3.20
   environ). Branchez-la en USB à un ordinateur, réveillée, et lancez une fois dans un terminal (PowerShell sous Windows) :

   ```
   ssh root@10.11.99.1 "rm-ssh-over-wlan on"
   ```

   Répondez `yes` si on vous le demande, puis tapez le mot de passe de l'étape 1 : rien ne s'affiche pendant la saisie.
   Débranchez ensuite : le réglage reste, même après une mise à jour de la tablette.
3. Dans Matothèque : **Paramètres › Intégrations › reMarkable — tablette**. Saisissez les deux, puis
   **Enregistrer** et **Tester**, tablette allumée et sur le Wi-Fi de la maison.
4. Conseil : réservez cette adresse à la tablette dans votre box ou votre routeur, sinon elle peut changer.

## Synchroniser

- Le bouton **Synchroniser** copie ce qui a changé. Matothèque essaie aussi seule, toutes les 30 minutes (réglable).
- La tablette dort presque tout le temps : **« en veille »** n'est pas une erreur. Réveillez-la et recommencez.
- Les **carnets** sont copiés et lus d'office. Un **PDF** de la tablette ne l'est que si vous l'ouvrez et cliquez
  « Copier et lire cette note ». Les livres EPUB sont ignorés.
- Sans Wi-Fi : bouton **Déposer**, avec un fichier `.rmdoc` ou PDF exporté de la tablette.

## Corriger le texte

- Écrivez directement dans la colonne de droite : tout **s'enregistre seul**. Un mot que l'IA n'a pas su lire est noté `[?]`.
- **Proposer une correction (IA)** : les changements s'affichent un par un, cliquez ceux que vous acceptez.
- **Revenir au texte lu** efface votre correction de la page.
- Si vous modifiez une page sur la tablette, elle seule est relue. Votre ancienne correction est gardée : vous
  choisissez de la reprendre ou de garder la nouvelle lecture.

## Les pages « à vérifier »

Devant une écriture illisible, une IA peut **inventer** un texte qui a l'air juste. Chaque page est donc relue, un peu
plus tard, par un **second modèle local**. Si les deux lectures divergent trop, ou si un **nombre** n'est pas lu
pareil, la page est marquée **à vérifier** et la raison s'affiche.

- **Voir la seconde lecture** montre l'autre texte ; **Choisir mot à mot** permet d'en reprendre les bons mots.
- **C'est vérifié** retire la marque. Corriger le texte ne suffit pas : c'est vous qui dites que la page est bonne.
- Sans marque, la page n'est pas garantie exacte : les deux modèles peuvent se tromper pareil. Relisez les montants et les
  dates importants.

Chaque note lue devient un PDF dans la GED, trouvable par son texte manuscrit.

## Ranger

**Ranger** met la note dans **Scans** : l'IA y propose un nom, un dossier et des étiquettes, et **rien ne bouge
sans votre validation**. Une note déjà rangée n'est plus retouchée ; si vous la modifiez ensuite sur la tablette,
la nouvelle version arrive comme un nouveau document.

## Si ça ne marche pas

| Message | Que faire |
|---|---|
| La tablette ne répond pas | La réveiller, vérifier le Wi-Fi et l'adresse |
| Accès SSH par le Wi-Fi coupé | La tablette est bien là, mais refuse : lancer la commande de l'étape 2 ci-dessus, en USB |
| Mot de passe refusé | Il change à chaque remise à zéro : relisez-le sur la tablette |
| Pas la tablette connue | Après une remise à zéro : Paramètres, **Tester**, puis « C'est bien ma tablette ». Sinon, vérifiez l'adresse |
| Version inconnue du format | Le logiciel de la tablette est plus récent que Matothèque : déposez la note en PDF en attendant |
