"""
Modèles Intervenant & Entretien — module emploi à domicile
==========================================================
Deux tables, et la façon dont elles se répartissent le travail est le seul vrai choix ici.

## `emploi_domicile_intervenants` — la PERSONNE

C'est **la même ligne du premier appel téléphonique jusqu'à la fin du contrat** : seul le
`statut` évolue (`a_contacter` → `entretien` → `retenue` → `employee` → `terminee` /
`ecartee`). Une table « candidates » et une table « salariées » obligeraient à ressaisir une
identité déjà connue **au moment où l'on signe** — le pire moment pour retaper une adresse.

## `emploi_domicile_entretiens` — la RENCONTRE

**Les réponses de la checklist appartiennent à l'entretien, pas à la personne.** C'était
l'erreur du plan initial, et elle se voit dès le deuxième rendez-vous : on revient chez la
même assistante maternelle, on repose une partie des questions, et certaines réponses ont
changé. Les écraser ferait disparaître l'information la plus utile — *ce qui a bougé entre
les deux visites*.

Un intervenant a donc N entretiens (appel, visite, seconde visite…), chacun avec :

- son **rendez-vous** (`date_prevue`, créneau, lieu) et son **statut** de suivi ;
- ses **réponses** (`reponses`, JSONB indexé par la **clé stable** des questions, cf.
  `services/emploi_domicile/contenu`) ;
- son **impression** et ses notes, écrites à chaud.

Un second entretien peut **reprendre** les réponses du précédent (`POST …/entretiens` avec
`reprendre_de`) : on ne repose pas quarante questions, on met à jour ce qui a changé — et
l'écran peut montrer les écarts.

## Pourquoi JSONB pour les réponses

Une table `reponses(entretien_id, cle, valeur)` n'apporterait qu'une jointure : Matothèque
est mono-utilisateur, les réponses se lisent et s'écrivent toujours **en bloc, pour un
entretien**, et jamais en travers de tous les entretiens. Même raisonnement que le suivi
porté par la ligne `jalons`.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric,
                        Text, UniqueConstraint, text)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.document import Base


class Intervenant(Base):
    """Une personne qu'on envisage d'employer, puis qu'on emploie."""

    __tablename__ = "emploi_domicile_intervenants"
    __table_args__ = (
        Index("ix_ed_intervenants_dossier", "dossier_id", "statut"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Rattaché au dossier qui porte la capacité `emploi-domicile` : « Devenir parent »
    # aujourd'hui, « Employer chez soi » demain. Supprimer le dossier emporte ses intervenants.
    dossier_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dossiers_thematiques.id", ondelete="CASCADE"), nullable=False
    )
    # Profil au sens de `services/emploi_domicile/profils` : il décide du guichet et du contrat.
    profil: Mapped[str] = mapped_column(Text, nullable=False, default="assmat")

    nom: Mapped[str] = mapped_column(Text, nullable=False)
    prenom: Mapped[str | None] = mapped_column(Text)
    telephone: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    commune: Mapped[str | None] = mapped_column(Text)
    adresse: Mapped[str | None] = mapped_column(Text, comment="Lieu d'accueil pour une assistante maternelle")

    # Agrément (profil assmat) — l'échéance est la donnée qu'on oublie de regarder.
    agrement_numero: Mapped[str | None] = mapped_column(Text)
    agrement_echeance: Mapped[date | None] = mapped_column(Date)
    places: Mapped[int | None] = mapped_column(Integer, comment="Nombre de places de l'agrément")

    # Conditions ANNONCÉES, en texte libre : « 4,20 € net/h », « 3,50 € + 4 € d'entretien ».
    # Un champ numérique forcerait à choisir entre brut et net au moment où l'on note à la
    # volée ce qui vient d'être dit au téléphone.
    tarif_annonce: Mapped[str | None] = mapped_column(Text)

    # DEUX questions, et non une seule mal posée.
    #
    # `disponible_le` : à partir de QUAND — une vraie date, donc comparable d'une candidate à
    # l'autre et triable. C'est ce qui décide quand on cherche pour une rentrée précise.
    #
    # `disponibilite` : QUELS jours, quels horaires, à quelles conditions — du texte libre,
    # parce qu'« lundi au jeudi, pas le mercredi après-midi » n'entre dans aucun champ typé.
    #
    # Les fondre en une seule colonne date ferait perdre le second, et les fondre en texte
    # rendrait le premier inutilisable pour comparer. Le champ texte existait déjà : il garde
    # ce qui y a été saisi, sous un libellé qui lui correspond enfin.
    disponible_le: Mapped[date | None] = mapped_column(Date)
    disponibilite: Mapped[str | None] = mapped_column(Text)

    # ── Disponibilités structurées (25/11/2026, demandé le 13/09) ─────────────────────
    # Trois questions du premier appel, chacune avec un état « non renseigné » (NULL) qui ne
    # doit JAMAIS se lire comme un « non » : une fiche remplie à moitié écarterait sinon
    # quelqu'un qu'on n'a pas encore interrogé — la même règle que le journal mensuel.
    #
    # `place_dispo` : 'oui' (place libre) | 'a_partir_du' (date = `disponible_le`) | 'non'
    # (pas de place sur les prochains mois) | NULL.
    place_dispo: Mapped[str | None] = mapped_column(Text)
    # `horaires` : {lundi: [{debut: "09:00", fin: "12:00"}, …], …} — PLUSIEURS plages par jour
    # (9 h-12 h puis 14 h-18 h est courant). Lu et écrit en bloc, jamais cherché : JSONB, comme
    # les réponses d'entretien. Jour absent = ne travaille pas. Validé par
    # `services/emploi_domicile/horaires.normaliser`. Le texte libre `disponibilite` garde les
    # exceptions (« sauf le mercredi pendant les vacances ») : la grille dit la règle.
    horaires: Mapped[dict | None] = mapped_column(JSONB)
    # `vacances_scolaires` : 'oui' | 'non' | NULL — « je n'ai pas demandé » n'est pas « non ».
    vacances_scolaires: Mapped[str | None] = mapped_column(Text)

    # ── Identité administrative — CHIFFRÉE AU REPOS (Fernet, cf. `services/crypto`) ────
    # Numéro de sécurité sociale et IBAN sont les deux données de cette fiche dont la fuite
    # ferait un vrai dégât : l'une identifie la personne de façon définitive, l'autre permet
    # un prélèvement. Elles ne servent qu'à **remplir la déclaration Pajemploi/CESU** une
    # fois par mois, et ne sont jamais ni cherchées, ni triées, ni agrégées — donc rien ne
    # justifie de les garder lisibles dans une sauvegarde de base.
    #
    # Elles ne sont **jamais rendues en clair par l'API** : l'écran n'en reçoit qu'un aperçu
    # masqué (`•••• 1234`) et une route dédiée les révèle à la demande, geste par geste.
    # Un champ qu'on affiche par défaut finit recopié dans une capture d'écran.
    numero_secu_chiffre: Mapped[str | None] = mapped_column(Text)
    iban_chiffre: Mapped[str | None] = mapped_column(Text)

    # 'a_contacter' | 'entretien' | 'retenue' | 'employee' | 'ecartee' | 'terminee'
    # Sans contrainte CHECK, comme `ressources.type` : ajouter un état ne doit pas demander
    # de migration.
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="a_contacter")
    note: Mapped[str | None] = mapped_column(Text)

    # Portrait : NOM DE FICHIER seul, le contenu vit dans `storage/intervenants/`. Stocker
    # l'image en base gonflerait chaque sauvegarde de la base d'un poids qui n'a rien à y faire.
    photo: Mapped[str | None] = mapped_column(Text)
    # Le portrait d'une personne identifiée est une donnée personnelle, et elle n'est pas de
    # nous : cocher que l'accord a été donné coûte une ligne et se demande une fois.
    photo_accord: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                               server_default=text("false"))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Entretien(Base):
    """Une rencontre avec un intervenant : le rendez-vous, et la checklist qu'on y remplit."""

    __tablename__ = "emploi_domicile_entretiens"
    __table_args__ = (
        Index("ix_ed_entretiens_intervenant", "intervenant_id", "rang"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    intervenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("emploi_domicile_intervenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    # 1, 2, 3… — l'ordre des rencontres. Sert à nommer (« 2ᵉ entretien ») et à proposer la
    # reprise des réponses du précédent.
    rang: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # 'telephone' | 'visite' | 'seconde_visite' | 'suivi'
    type: Mapped[str] = mapped_column(Text, nullable=False, default="visite")

    # Le rendez-vous. `date_prevue` sans heure = journée entière, comme pour les jalons.
    date_prevue: Mapped[date | None] = mapped_column(Date)
    # Horaires en TEXTE « HH:MM » : ces heures sont locales et flottantes (14 h chez elle
    # reste 14 h), alors qu'un type horaire invite à des conversions de fuseau qui
    # décaleraient le rendez-vous. Même choix que `jalons`.
    heure_debut: Mapped[str | None] = mapped_column(Text)
    heure_fin: Mapped[str | None] = mapped_column(Text)
    lieu: Mapped[str | None] = mapped_column(Text)

    # 'planifie' | 'fait' | 'annule'
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="planifie")

    # Réponses de la checklist, indexées par la CLÉ STABLE de la question :
    #   {"lieu_animaux_tabac": {"avis": "reserve", "texte": "un chien, calme"}}
    # `avis` ∈ 'ok' | 'reserve' | 'non' | null (pas encore répondu).
    # `text("'{}'")` — ni chaîne (ré-échappée par SQLAlchemy, PostgreSQL refuse la table), ni
    # cast `::jsonb` (SQL brut que SQLite, la base des tests, ne comprend pas).
    # Cf. `models/dossier.modules` : les deux pièges y sont détaillés.
    reponses: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict,
                                           server_default=text("'{}'"))

    # Ce qu'aucune grille ne capture, et qui décide pourtant : l'impression générale.
    # 1 à 5, saisie APRÈS la visite. Volontairement séparée des réponses : une grille
    # parfaitement remplie ne fait pas une bonne rencontre.
    impression: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)

    # Jalon créé depuis cet entretien, s'il a été posé dans le planning du dossier. On garde
    # le lien pour ne pas en créer deux, et pour proposer l'export .ics déjà en place.
    jalon_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jalons.id", ondelete="SET NULL"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Contrat(Base):
    """
    Le contrat de travail préparé pour un intervenant.

    **Un seul champ porte la saisie** (`champs`, JSONB) plutôt qu'une trentaine de colonnes :
    un contrat de garde d'enfant et un contrat d'aide ménagère n'ont pas les mêmes rubriques,
    et chaque profil ajouté demanderait sinon sa migration. Ces valeurs ne sont ni cherchées,
    ni filtrées, ni agrégées — elles sont lues et écrites **en bloc, pour un contrat**.

    `texte` est le Markdown **tel qu'il sera exporté**, après les corrections de l'utilisateur.
    On le stocke plutôt que de le régénérer à la lecture : un contrat relu et amendé ne doit
    pas se faire réécrire par une génération ultérieure, et surtout pas après signature.

    `bareme_verifie_le` **gèle** la date du barème utilisé au moment de la génération. Un
    contrat se relit des années plus tard : savoir sur quel millésime il a été bâti fait la
    différence entre un document vérifiable et un document qui a l'air juste.
    """

    __tablename__ = "emploi_domicile_contrats"
    __table_args__ = (
        Index("ix_ed_contrats_intervenant", "intervenant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    intervenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("emploi_domicile_intervenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Profil GELÉ à la création : il décide du gabarit et du guichet. Le relire sur
    # l'intervenant ferait changer un contrat signé si sa fiche évoluait.
    profil: Mapped[str] = mapped_column(Text, nullable=False, default="assmat")

    # 'brouillon' | 'a_signer' | 'signe' | 'termine'
    statut: Mapped[str] = mapped_column(Text, nullable=False, default="brouillon")
    titre: Mapped[str] = mapped_column(Text, nullable=False, default="Contrat de travail")

    champs: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict,
                                         server_default=text("'{}'"))
    texte: Mapped[str | None] = mapped_column(Text, comment="Markdown éditable, tel qu'exporté")

    genere_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bareme_verifie_le: Mapped[date | None] = mapped_column(Date)
    # Document GED créé au dépôt du contrat, s'il a été déposé.
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class MoisTravaille(Base):
    """
    Un mois d'un contrat : ce qui a été **réellement** fait.

    ## Pourquoi rattaché au CONTRAT et pas à la personne

    C'est le contrat qui porte les heures prévues, le taux et le régime — donc la seule
    référence permettant de dire « ce mois s'écarte de ce qui était convenu ». Une personne
    peut d'ailleurs enchaîner deux contrats (avenant refusé, reprise après interruption) :
    accrocher le journal à la personne mélangerait des mois qui ne se comparent pas.

    ## À quoi ça sert, concrètement

    1. **Remplir la déclaration mensuelle** (Pajemploi ou CESU) : heures, jours d'accueil,
       repas, kilomètres — c'est exactement ce que le formulaire demande, et ce qu'on cherche
       sinon dans un carnet ou dans sa mémoire.
    2. **Donner le RÉALISÉ de l'année** : la déclaration fiscale veut ce qui a été versé, pas
       le prévisionnel du contrat. Sans ces douze lignes, tout total annuel serait inventé.
    3. **Rendre calculable la régularisation annuelle**, que le contrat décrit sans que rien
       n'aide à la faire.

    ⚠️ Matothèque ne produit **aucun bulletin de salaire** : il est édité par Pajemploi ou le
    CESU à partir de la déclaration, et c'est lui qui fait foi. Ce journal prépare la saisie,
    il ne la remplace pas.
    """

    __tablename__ = "emploi_domicile_mois"
    __table_args__ = (
        # Un seul enregistrement par mois et par contrat : deux lignes pour le même mois
        # donneraient deux totaux annuels différents selon celle qu'on lit.
        UniqueConstraint("contrat_id", "annee", "mois", name="uq_ed_mois_contrat_periode"),
        Index("ix_ed_mois_contrat", "contrat_id", "annee", "mois"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    contrat_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("emploi_domicile_contrats.id", ondelete="CASCADE"),
        nullable=False,
    )
    annee: Mapped[int] = mapped_column(Integer, nullable=False)
    mois: Mapped[int] = mapped_column(Integer, nullable=False, comment="1 à 12")

    # `Numeric` et non du texte : ces valeurs sont ADDITIONNÉES pour le total annuel, et un
    # flottant perdrait des centimes sur douze mois. (Le tarif annoncé d'un intervenant, lui,
    # reste du texte : il se note à la volée pendant un appel, il ne se calcule pas.)
    heures: Mapped[float | None] = mapped_column(Numeric(7, 2), comment="Heures réellement effectuées")
    jours_accueil: Mapped[int | None] = mapped_column(Integer)
    repas: Mapped[int | None] = mapped_column(Integer, comment="Nombre de repas fournis")
    km: Mapped[float | None] = mapped_column(Numeric(8, 2))
    # Jours d'absence de l'enfant, pour mémoire : ils n'entrent pas dans le calcul (la
    # mensualisation reste due), mais ils expliquent un écart d'heures qu'on ne comprendrait
    # pas six mois plus tard.
    absences: Mapped[int | None] = mapped_column(Integer)

    # `true` = la déclaration du mois a été faite auprès du guichet. C'est la seule question
    # qu'on se pose en rouvrant l'écran : « est-ce que j'ai déclaré ce mois-là ? »
    declare: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                          server_default=text("false"))
    note: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
