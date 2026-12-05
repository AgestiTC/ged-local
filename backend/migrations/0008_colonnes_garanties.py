"""
Colonnes dont l'ABSENCE casserait les lectures d'une table (l'ORM sélectionne tout le modèle) : on ne se
contente pas d'un essai « reportable ». On regarde d'abord le catalogue (sans verrou) — donc aucun ACCESS
EXCLUSIVE aux démarrages suivants — puis on insiste (nouveaux essais si le verrou n'est pas obtenu).
Les tables sont toutes tentées ; un échec fait reporter la migration, rejouée au démarrage suivant.
"""
from typing import TYPE_CHECKING

from migrations import MigrationReportee

if TYPE_CHECKING:
    from migrations._contexte import Contexte

NOM = "0008_colonnes_garanties"
DESCRIPTION = "Colonnes garanties : doublon_de, texte_len, reprises des jobs, mails, agenda, scans, RAG"
POSTGRES_SEULEMENT = True


async def appliquer(ctx: "Contexte") -> None:
    echecs: list[MigrationReportee] = []

    async def garantir(table: str, colonnes: dict[str, str]) -> None:
        try:
            await ctx.garantir(table, colonnes)
        except MigrationReportee as e:
            echecs.append(e)

    await garantir("documents", {"doublon_de": "UUID"})
    # Taille du texte en octets (étape 15) : l'ORM la sélectionne à chaque lecture de `documents`, donc
    # GARANTIE. Ajout instantané (colonne nullable sans défaut) ; le REMPLISSAGE des ~550 000 lignes existantes
    # n'a PAS lieu ici (il retarderait le démarrage) : `remplir_texte_len`, lancé par le worker en tâche de fond.
    await garantir("documents", {"texte_len": "INTEGER"})
    # Reprise différée d'un job IA en incident passager (plan lots IA, étape 5) : TOUT le code qui lit
    # `jobs` (l'ORM sélectionne chaque colonne du modèle) en dépend — sans elles, plus aucun job ne
    # démarre. On les GARANTIT donc (catalogue, puis nouveaux essais), en un seul ALTER, au lieu de les
    # laisser à `_migration()` dont un verrou non obtenu est avalé en silence. Rien ne lit ces colonnes
    # avant : le worker démarre APRÈS `init_db` (main.py, lifespan).
    await garantir("jobs", {"essais": "INTEGER NOT NULL DEFAULT 0", "pas_avant": "TIMESTAMPTZ"})
    await garantir("projets_publieurs", {"depot_cockpit": "BOOLEAN NOT NULL DEFAULT false"})
    # Liste fermée des catégories (prompts A3) : lues par l'ORM à chaque lecture de fiche.
    await garantir("metadonnees_ia", {"categorie_origine": "TEXT",
                                      "categorie_manuelle": "BOOLEAN NOT NULL DEFAULT false"})
    # Corrections faites à la main, protégées des réenrichissements (plan RAG, B7).
    # Le classement apprend des retours (plan RAG, B4) : vecteur de chaque question jugée.
    await garantir("rag_retours", {"embedding_question": "JSONB", "modele_embedding": "TEXT"})
    # Réponses validées = fiches réponses (plan RAG, B5) : empreintes des sources à la validation.
    await garantir("rag_retours", {"empreintes_sources": "JSONB"})
    await garantir("metadonnees_ia", {"champs_manuels": "TEXT[] NOT NULL DEFAULT '{}'",
                                      "corrige_le": "TIMESTAMPTZ"})
    # Proposition de rangement d'un scan par l'IA (plan scans, phase 5) : lue par l'ORM avec la boîte.
    await garantir("scans", {
        "proposition_ia": "JSONB",
        "correction_ia": "JSONB",
        "utilisateur_id": "UUID REFERENCES utilisateurs(id) ON DELETE SET NULL"})
    # Relève enrichie des mails (plan mails-tri-pj, M1) : en-têtes de tri et vraies pièces jointes.
    # Lues par l'ORM à chaque lecture de la liste des mails : garanties, pas seulement tentées.
    await garantir("mail_messages", {"entetes_tri": "JSONB", "pieces": "JSONB"})
    # Tri des mails (M3+) : catégorie, qui l'a posée, pourquoi, désabonnement.
    await garantir("mail_messages", {"categorie": "TEXT", "categorie_par": "TEXT", "tri_raison": "TEXT",
                                     "abonnement": "JSONB"})
    # Indésirables (M2) : verdict, qui l'a rendu, pourquoi.
    await garantir("mail_messages", {"indesirable": "BOOLEAN", "indesirable_par": "TEXT",
                                     "indesirable_raison": "TEXT"})
    await garantir("mail_messages", {"statut_propose": "TEXT"})   # tri proposé (mails-tri-pj, M4)
    # Agenda CalDAV relu par son lien iCal (30/11/2026, PRO-MIS) : lien chiffré.
    await garantir("agenda_sources", {"url_lecture_chiffree": "TEXT"})
    # Lecture « par liste » d'un agenda CalDAV lent (02/12/2026, PRO-MIS).
    await garantir("agenda_sources", {"lecture_liste": "BOOLEAN NOT NULL DEFAULT false"})
    # Dossier Spam relevé en lecture (M1b) : suivi par boîte.
    await garantir("mail_comptes", {"spam_dossier": "TEXT", "spam_uidvalidity": "BIGINT",
                                    "spam_dernier_uid": "INTEGER"})
    await garantir("scan_profils", {
        "proprietaire_id": "UUID REFERENCES utilisateurs(id) ON DELETE CASCADE"})

    if echecs:
        raise echecs[0]
