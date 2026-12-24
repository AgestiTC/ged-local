# Plan — Barre de navigation en haut et thèmes des saisons et des fêtes

> **État :** terminé — décisions T1 à T6 **validées par Thomas le 15/12/2026** (toutes les recommandations retenues) ; étapes 1 à 8 livrées (v1.336.0, barre allégée v1.336.1, barre festive v1.340.0) ; aide « Choisir l'apparence de Matothèque » publiée au wiki (page 295).
> Origine : capture de la barre de Dolibarr (barre verte en haut, menus déroulants, pastilles à droite,
> guirlande de Noël sous la barre) et demande de thèmes par saison ou grande fête, avec un bouton
> « Laisser Matothèque suivre le calendrier ».

## Ce qui existe aujourd'hui

- **Menu latéral** : `components/layout/Sidebar.tsx` (375 lignes), alimenté par `menuDefinition.ts`
  (`MENU` : 6 groupes — Créer, Documents, Communication, Personnel & foyer, Intégrations,
  Administration), repliable par le logo, tiroir sur téléphone (v1.333.3).
- **En-tête** : `Header.tsx` (cloche, mails, briefing, tâches en cours, menu utilisateur).
- **Thème** : clair / sombre seulement (`stores/themeStore.ts`, classe `dark` sur `<html>`, choix
  gardé dans le navigateur, pas en base).
- **Couleurs figées** : `primary` est écrit en dur dans `tailwind.config.js` : impossible de changer de
  palette sans reconstruire l'écran.
- **CSP bloquante** (v1.308.0) : images seulement depuis `CSP_IMG_SRC`, styles en ligne permis. Les
  décors doivent donc être **embarqués dans l'appli** (SVG), jamais chargés depuis Internet.

## Décisions (T1 à T6, validées le 15/12/2026 : colonne « Recommandation » retenue)

| # | Sujet | Recommandation | Autre choix possible |
|---|---|---|---|
| T1 | **Menu** | **Barre en haut par défaut**, comme Dolibarr : un menu déroulant par groupe, pastilles et menu utilisateur à droite. Le menu latéral reste un **choix** dans Paramètres. Sur téléphone, le tiroir actuel est gardé | Remplacer le menu latéral partout, sans choix |
| T2 | **Décor** | Une **frise sous la barre** propre à chaque thème (guirlande, citrouilles, œufs…), légère, en SVG embarqué ; neige ou confettis seulement si l'utilisateur les allume ; rien ne bouge si le système demande « réduire les animations » | Décor plus présent (fond de page, logo modifié) |
| T3 | **Dates des fêtes** | **Calculées exactement** par l'appli : Pâques par le calcul du comput, Mardi gras = Pâques − 47 jours, Chandeleur le 2 février, Épiphanie le 6 janvier… Chaque thème a une **plage modifiable** par l'utilisateur | Plages fixes, non modifiables |
| T4 | **Rôle de l'IA** dans « Suivre le calendrier » | L'IA locale **choisit une fois par jour, la nuit**, le thème **parmi la liste**, d'après la date, le mois, la saison et les fêtes ; elle ne peut pas inventer de thème. Si l'IA ne répond pas, le calendrier exact (T3) décide. Les dates des fêtes ne sont jamais laissées à l'IA (elle peut se tromper sur Pâques) | Pas d'IA : le calendrier seul décide (exact, instantané, ne charge pas la carte graphique) |
| T5 | **Pour qui** | **Chaque utilisateur** choisit son thème (gardé en base, suit d'un appareil à l'autre) ; l'administrateur fixe le thème par défaut | Un seul thème pour toute la maison |
| T6 | **Où dans Paramètres** | Nouvelle section **Apparence**, thème **Système** (barre en haut ou menu latéral, clair/sombre, thème des saisons, décor) | Thème **Personnel & foyer** |

## Les thèmes proposés

| Thème | Période par défaut (modifiable) | Couleurs | Frise |
|---|---|---|---|
| Neutre | hors fête | bleu actuel | aucune |
| Jour de l'an | 31 déc. → 2 janv. | nuit et or | confettis, serpentins |
| Épiphanie | 3 → 10 janv. | or et crème | couronnes, fèves |
| Chandeleur | 1er → 3 févr. | beurre et caramel | crêpes |
| Mardi gras | Pâques − 52 → Pâques − 47 | violet, vert, or | masques |
| Pâques | Pâques − 7 → Pâques + 1 | pastels | œufs, cloches |
| Été | 21 juin → 20 août | turquoise et soleil | soleils, vagues |
| Rentrée | 21 août → 15 sept. | bleu cartable et rouge | crayons, cahiers |
| Halloween | 24 oct. → 1er nov. | orange et nuit | citrouilles, chauves-souris |
| Noël | 1er → 30 déc. | vert sapin et rouge | guirlande (comme la capture) |

Chaque thème a sa version **claire et sombre** : le choix clair/sombre actuel reste valable.

## Points de vigilance

- **Lisibilité d'abord** : chaque palette passe un contrôle de contraste (texte sur barre, boutons) ; une
  palette illisible n'est pas livrée.
- **Pas d'image venue d'Internet** (CSP, 100 % local) : décors en SVG dans le code de l'écran.
- **Pas de flash au chargement** : le thème du jour est appliqué avant le premier rendu, comme le
  clair/sombre aujourd'hui (`index.html`).
- **Téléphone** : la frise est réduite ou cachée sous une certaine largeur ; boutons d'au moins 44 px.
- **IA** : usage `theme_saison` déclaré dans `runtime_config`, lot de nuit, réponse limitée à un
  identifiant de la liste ; aucune donnée personnelle dans la question.

## Étapes

### Étape 1 — Cadrage : valider T1 à T6
**Fait le 15/12/2026** : Thomas suit toutes les recommandations ; liste des thèmes et périodes gardée telle quelle.

### Étape 2 — Couleurs en variables
Les couleurs `primary` de Tailwind deviennent des variables CSS, avec une palette par thème, en clair et
en sombre. **Aucun changement visible** à cette étape : le thème Neutre reprend les couleurs actuelles.

**Fait le 15/12/2026.** Constat : `primary` n'était utilisé nulle part ; la vraie couleur d'accent est la
palette `blue` de Tailwind (≈1 000 emplois dans 176 fichiers, `sky` et `indigo` à la marge). C'est donc
`blue` (et `primary`, gardé en alias) qui pointe sur `--accent-50` … `--accent-950`, avec l'opacité
(`bg-blue-50/40`). Les palettes des 10 thèmes sont dans `frontend/src/themes/palettes.js` (source unique,
lue par `tailwind.config.js`) : `:root` = Neutre = le bleu de Tailwind à l'identique, `html[data-theme]`
pour les autres. Une seule échelle sert le clair et le sombre ; `palettes.test.ts` vérifie les contrastes
des deux modes (texte, boutons, pastilles). Thèmes chauds : échelle décalée d'un cran (Épiphanie de deux
à partir de 500). `sky`/`indigo` et les couleurs écrites en hexadécimal (graphiques) ne suivent pas le
thème : à reprendre au cas par cas si la recette le demande.

### Étape 3 — Barre de navigation en haut
Nouveau composant de barre : un menu déroulant par groupe de `MENU` (mêmes droits, mêmes conditions que
le menu latéral), pastilles, cloche et menu utilisateur à droite, entrée active marquée. Choix « barre en
haut / menu latéral » ; tiroir gardé sur téléphone. Navigation au clavier dans les menus déroulants.

**Fait le 15/12/2026.** `components/layout/BarreNavigation.tsx` dessine `MENU` (mêmes droits via
`entreesVisibles`) ; le chargement du contexte (rôle, wiki, HuggingFace, page Administration) est sorti de
la Sidebar dans `hooks/useContexteMenu.ts`, partagé. Fond de barre = `bg-blue-700` (donc l'accent du thème) ;
l'en-tête existant se loge à droite dans une capsule blanche (`Header integre`). Disposition dans
`stores/apparenceStore.ts` (défaut « haut », gardée sur l'appareil jusqu'à l'étape 6) ; bouton ▯ dans
l'en-tête pour basculer. Sur téléphone, rien ne change (tiroir). Libellés des groupes seulement ≥ 1536 px,
icônes en dessous ; sous 1280 px, nom de l'appli, précédent / suivant / rafraîchir masqués dans la barre ;
si la place manque encore, la capsule passe à la ligne au lieu de recouvrir le menu (défaut vu à 1440 px
lors de la vérification). Le logo et trois remaps du mode sombre (`index.css`) suivent aussi l'accent.
Limite : « Dossiers » est un simple lien dans la barre (l'arborescence reste dans le menu latéral).

### Étape 4 — Catalogue des thèmes et frises
Les 10 thèmes (palette + frise SVG), la frise sous la barre, la neige ou les confettis en option,
respect de « réduire les animations ».

**Fait le 15/12/2026.** `frontend/src/themes/Frise.tsx` : `DECORS` (motif SVG en tuile 40 × 18 répétée,
libellé, particules éventuelles), `Frise` (bande sous la barre, cachée sous `sm`), `Particules` (neige à
Noël, confettis au Jour de l'an et à Mardi gras ; `pointer-events-none` ; coupées par
`prefers-reduced-motion` dans `index.css`). `stores/apparenceStore.ts` porte désormais les préférences
(disposition, mode calendrier/fixe, thème fixe, plages, frise, animations) et `themeAffiche()` (fixe →
calendrier, ou choix de l'IA s'il vise CE jour et un thème de la liste ; des plages modifiées priment sur
l'IA). `hooks/useThemeSaison.ts` pose `data-theme` sur `<html>` (recalcul toutes les 10 min, pour passer
minuit). **Anti-flash** : le script en ligne de `index.html` pose aussi le dernier thème
(`matotheque-theme-du-jour`) — son empreinte a été recopiée dans `security-csp.conf.template`
(`test_nginx_entetes.py` vert). ⚠️ Conséquence à la livraison : **le thème Noël s'affiche dès le
déploiement** (calendrier par défaut, 1er → 30 déc.).

### Étape 5 — Calendrier des fêtes
Calcul exact des dates (comput de Pâques, Mardi gras, fêtes fixes, saisons), plages modifiables, thème
du jour. Tests sur les années 2026 à 2035 (Pâques connues).

**Fait le 15/12/2026** (avancée avant l'étape 3 : calcul pur, dont dépendent les étapes 4, 6 et 7).
`frontend/src/themes/calendrier.ts` : comput grégorien, bornes « date fixe » ou « Pâques ± n jours »,
plage qui enjambe le 1er janvier, plages de l'utilisateur fusionnées sur les défauts (une plage mal
formée garde son défaut). **Chevauchement** (Mardi gras sur la Chandeleur quand Pâques tombe tôt, ex.
2035) : la plage la plus courte gagne. Pâques 2024-2035 vérifiées ; côté serveur, l'étape 7 reprendra
`_paques` de `services/conges/regles.py` avec les mêmes dates de référence.

### Étape 6 — Réglages Apparence
Préférences par utilisateur en base (thème fixe ou « Laisser Matothèque suivre le calendrier », plages,
décor, barre ou menu), défaut fixé par l'administrateur, section **Système › Apparence** avec aperçu.

**Fait le 15/12/2026.** Table `apparence_utilisateur` (une ligne JSON par personne ; « poste local »
quand l'authentification est coupée), routes `GET/PUT/DELETE /api/apparence` et `PUT /api/apparence/defaut`
(administrateur seul), défaut de la maison et choix de l'IA dans la configuration interne
(`apparence_defaut`, `theme_ia_choix`). Écran `components/settings/ReglagesApparence.tsx`, servi dans
**Paramètres › Système › Apparence** et en page `/apparence` (menu du compte, icône palette) : menu
en haut ou à gauche, thème fixe ou calendrier, cartes des 10 thèmes avec couleurs et frise, période
modifiable par thème, frise et neige/confettis (coupées si le système demande moins d'animations),
« Revenir à l'apparence par défaut ». Les préférences suivent la personne d'un appareil à l'autre ;
le thème du jour reste aussi sur l'appareil pour s'afficher sans clignotement au chargement.

### Étape 7 — Choix du thème par l'IA
Tâche de nuit : l'IA locale choisit le thème du lendemain parmi la liste, d'après la date et le
calendrier ; repli sur le calendrier exact si l'IA ne répond pas ou répond hors liste. Le choix et sa
raison sont visibles dans Apparence.

**Fait le 15/12/2026.** `backend/services/theme_ia.py` : lot GPU `theme_saison` enfilé une fois par nuit à
`theme_ia_heure` (23:30, heure de Paris ; `theme_ia_actif` = « false » le coupe), pour le lendemain.
Calendrier serveur dans `theme_saison.py` (Pâques = `_paques` des congés), comparé par un test à celui de
l'écran. **Garde-fous** : l'IA ne reçoit que la date et une liste courte (thème du calendrier + fêtes à
moins de 7 jours devant ou 3 derrière ; le « neutre » seulement hors fête, l'IA ne peut donc pas éteindre
Noël) ; **un seul thème possible = aucun appel** (presque toute l'année) ; réponse hors liste, IA absente
ou modèle GECO = calendrier. Prompt `apparence.theme_du_jour` (modifiable dans Paramètres › Prompts),
usage modèle `theme_saison` (sans réglage : le modèle par défaut). Le choix est rangé dans
`theme_ia_choix` avec `par` (« ia » ou « calendrier ») : l'écran n'écrit « choisi par l'IA » que si elle
a vraiment tranché, pour ce jour-là. Essai réel sur llama3.1 (31/12, 2/1, 18/6) : réponses dans la
liste, ~1 s chacune.

### Étape 8 — Recette et aide
Parcours sur pile jetable (dates simulées : 6 janvier, Mardi gras, Pâques, 31 octobre, 24 décembre),
par la route HTTP du LAN et sur téléphone ; aide `docs/aide/apparence.md` à publier au wiki.

**Fait le 15/12/2026** sur pile jetable, horloge du navigateur simulée : 6 janvier → Épiphanie, 15 et
24 décembre → Noël, choix de l'IA rangé en base pour le 31 décembre → appliqué et annoncé avec sa raison ;
calendrier serveur vérifié sur Mardi gras, Pâques, 31 octobre et le chevauchement Chandeleur/Mardi gras
de 2035 (tests). Téléphone (390 px) : tiroir, pas de frise, écran Apparence lisible. Clair et sombre,
1024 et 1440 px vus à l'étape 3. La pile jetable étant servie en HTTP, aucune API réservée au contexte
sécurisé n'est utilisée. Aide écrite : `docs/aide/apparence.md` (à publier au wiki après livraison).
