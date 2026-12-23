"""
Extraction — enrichissement IA d'un document (étape 14 bis : découpé de `extraction.py`)
=====================================================================================
Catégorie, tags, résumé, entités : interrogation des modèles candidats, classement final, écriture de la
fiche `metadonnees_ia`. Mixin hérité par `ExtractionService` : `self.ollama` vient de lui.
"""

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from logger import get_logger
from models.document import Document
from models.metadata import MetadonneeIA
from models.plaud import SOURCE as SOURCE_PLAUD
from services import (
    categories,
    classement_echecs,
    corrections,
    ia_echecs,
    intentions,
    prompts,
    regles_classement,
)
from utils.json_ia import lire_objet

log = get_logger(__name__)
settings = get_settings()


# Niveaux de confidentialité autorisés par la contrainte DB (metadonnees_ia_..._check).
# Le LLM renvoie parfois une valeur hors-liste (« public », « privé »…) → on borne à « normal »
# pour ne pas faire échouer l'insertion.
_NIVEAUX_CONF = {"normal", "confidentiel", "restreint"}


def _enrichissement_exploitable(data: object) -> bool:
    """
    Le JSON renvoyé par le LLM contient-il au moins une **catégorie** ?

    `format="json"` garantit un JSON *valide*, pas un JSON *utile*. Quand le prompt dépasse le
    contexte d'Ollama (4096 tokens par défaut), Ollama tronque le DÉBUT — donc les consignes — et
    le modèle renvoie `{}` ou des clés sans rapport. Accepté tel quel, ce vide marquait le doc
    « enrichi » sans catégorie : 1 220 docs longs relancés en boucle sans jamais bouger (16/09/2026).
    """
    if not isinstance(data, dict):
        return False
    categorie = data.get("categorie")
    return isinstance(categorie, str) and bool(categorie.strip())


def _niveau_conf(valeur) -> str:
    """Normalise le niveau de confidentialité IA vers une valeur autorisée (défaut « normal »)."""
    n = valeur.strip().lower() if isinstance(valeur, str) else ""
    return n if n in _NIVEAUX_CONF else "normal"


def _entites(data: dict) -> dict:
    """Entités de la réponse IA, toujours un objet : `None` s'écrirait en JSON `null`, que le déclencheur
    de recherche de `metadonnees_ia` refuse (`jsonb_each`) — l'enrichissement entier échouait."""
    e = data.get("entites")
    return e if isinstance(e, dict) else {}


class EnrichissementMixin:
    """Enrichissement IA (usage « enrichissement »)."""

    async def _enrich(self, doc: Document, texte: str, db: AsyncSession, *, lever_passager: bool = False) -> bool:
        """Usage « enrichissement » déclaré à la passerelle pour tous les appels du bloc."""
        from services.ollama_service import usage_ia
        with usage_ia("enrichissement"):
            return await self._enrich_sans_usage(doc, texte, db, lever_passager=lever_passager)

    async def _enrich_sans_usage(self, doc: Document, texte: str, db: AsyncSession, *,
                                 lever_passager: bool = False) -> bool:
        """
        Enrichit un document via Ollama : catégorie, tags, résumé, entités.
        Stocke le résultat dans metadonnees_ia.

        Un autre modèle est essayé si le modèle demandé est ABSENT (404 « model … not found »), en erreur
        définitive (HTTP 400…) ou si sa réponse est inexploitable (sans catégorie : ancien contrat). Un incident PASSAGER
        (délai dépassé, 504, connexion…) n'en déclenche AUCUN : un modèle de plus à charger sur une
        carte saturée aggraverait l'incident (plan lots IA, étape 5). `lever_passager=True` (job
        `ia_enrich`) lève alors `EchecPassager`, que le worker reporte ; sinon (process_file,
        process_zip) l'enrichissement est abandonné et rend False, comme avant.
        """
        prompt = await self._prompt_enrichissement(doc, texte, db)

        # Modèles à essayer pour l'usage « enrichissement » : modèle configuré, puis fallback
        # sur les autres modèles texte INSTALLÉS (même famille). Évite l'échec si le modèle
        # configuré est absent/en erreur.
        from services import runtime_config
        candidats = await runtime_config.model_candidates("enrichissement")
        if not candidats:
            candidats = [runtime_config.model_for("enrichissement")]

        data, modele = await self._interroger_candidats(doc, prompt, candidats, lever_passager)
        if data is None:
            log.warning("Enrichissement abandonné — aucun modèle n'a produit de JSON exploitable",
                        doc_id=str(doc.id), candidats=candidats)
            return False

        try:
            # Vérifier si une metadonnee_ia existe déjà (pré-créée par folder_tag)
            existing_meta = (await db.execute(
                select(MetadonneeIA).where(MetadonneeIA.document_id == doc.id)
            )).scalar_one_or_none()
            classement = await self._classement_final(doc, data, existing_meta, db)
            meta = await self._ecrire_metadonnees(doc, data, modele, classement, existing_meta, db)
            log.info("Enrichissement IA OK", doc_id=str(doc.id), categorie=meta.categorie)
            return True
        except Exception as e:
            log.warning("Stockage métadonnées IA échoué", doc_id=str(doc.id), erreur=str(e))
            return False

    async def _prompt_enrichissement(self, doc: Document, texte: str, db: AsyncSession) -> str:
        """Prompt d'enrichissement : consignes, exemples corrigés à la main, nom du fichier et texte tronqué."""
        # Tronquer à ~16k chars (≈ 4-5k tokens) : tient largement dans `ollama_num_ctx` (16384),
        # consignes comprises — au-delà, Ollama couperait le DÉBUT du prompt.
        texte_tronque = texte[:16000]

        # Le NOM DU FICHIER est souvent le signal le plus fiable pour classer (ex.
        # « TC-Carburant.pdf » → note de frais), surtout quand un scan rend peu de texte OCR.
        # Corrections faites à la main sur des documents proches (B7) : montrées comme exemples.
        exemples = await corrections.exemples_pour(db, doc)
        prompt = (
            f"{prompts.texte_cadre('enrichissement')}\n\n"
            + (f"{exemples}\n\n" if exemples else "")
            + f"Nom du fichier : {doc.nom or '(inconnu)'}\n\n"
            f"Document à analyser :\n{prompts.encadrer_donnee(texte_tronque, 'document')}"
        )
        return prompt

    async def _interroger_candidats(self, doc: Document, prompt: str, candidats: list[str],
                                    lever_passager: bool) -> tuple[dict | None, str]:
        """Interroge les modèles candidats dans l'ordre. Rend `(données, modèle)` ; données None si aucun n'a
        produit de JSON exploitable. Lève `EchecPassager` sur un incident passager si `lever_passager`."""
        # Pour chaque modèle : format="json" → Ollama garantit un JSON valide ; 1 retry si le
        # parse échoue OU si le JSON est vide (sans catégorie). Appel LLM en erreur (modèle
        # absent, Ollama KO) → on bascule au suivant.
        data, modele, abandon = None, candidats[0], False
        for cand in candidats:
            reponse_ok = False
            for tentative in (1, 2):
                try:
                    reponse = await self.ollama.generate(prompt, model=cand, format="json",
                                                         rejouer_apres_attente=False)
                    candidat_data = lire_objet(reponse)
                    if candidat_data is None:
                        raise json.JSONDecodeError("Aucun objet JSON dans la réponse", reponse, 0)
                    if not _enrichissement_exploitable(candidat_data):
                        log.warning("Réponse LLM sans catégorie — ignorée", doc_id=str(doc.id), modele=cand,
                                    tentative=tentative, nb_chars_prompt=len(prompt), reponse=reponse[:200])
                        await ia_echecs.noter(cand, "enrichissement", nature="inexploitable",
                                              message=f"réponse sans catégorie : {reponse[:200]}")
                        continue
                    # Usage confié à l'AIGUILLEUR : la fiche porte le modèle qui a VRAIMENT répondu.
                    data, modele, reponse_ok = candidat_data, intentions.modele_repondu(cand), True
                    break
                except json.JSONDecodeError as e:
                    log.warning("Réponse LLM non-JSON", doc_id=str(doc.id), modele=cand, tentative=tentative, erreur=str(e))
                    await ia_echecs.noter(cand, "enrichissement", nature="non_json", message=str(e))
                except Exception as e:  # noqa: BLE001 — conduite selon la nature de l'échec
                    nature = classement_echecs.classer_echec(e)
                    if nature == classement_echecs.PASSAGER:
                        # Seul l'incident PASSAGER interdit un autre modèle : en charger un de plus sur une
                        # carte saturée aggraverait l'incident.
                        log.warning("Enrichissement interrompu par un incident passager — aucun autre modèle",
                                    doc_id=str(doc.id), modele=cand, erreur=classement_echecs.decrire_echec(e))
                        if lever_passager:
                            raise classement_echecs.EchecPassager(
                                classement_echecs.decrire_echec(e), "l'enrichissement") from e
                        abandon = True
                        break
                    # Modèle absent OU erreur définitive (HTTP 400…) : modèle suivant, comme avant l'étape 5.
                    log.warning("Appel LLM échoué — bascule modèle suivant", doc_id=str(doc.id), modele=cand,
                                nature=nature, erreur=str(e))
                    break
            if abandon:
                break
            if reponse_ok:
                if cand != candidats[0]:
                    log.info("Enrichissement via modèle de secours", doc_id=str(doc.id), modele=cand)
                break
        return data, modele

    async def _classement_final(self, doc: Document, data: dict, existing_meta: MetadonneeIA | None, db: AsyncSession) -> dict:
        """Tags finaux, catégorie (liste fermée, règle `fixe` comprise) et sous-catégorie à écrire."""
        tags_existants = existing_meta.tags or [] if existing_meta else []
        tags_ia = data.get("tags") or []
        # Tag d'extension (pdf, xlsx, docx…) — pour filtrer par type de fichier.
        ext_tag = (doc.extension or "").strip().lower()
        # Tags dossier + IA sans doublons, puis le tag extension (en tête, dédupliqué).
        tags_finaux = tags_existants + [t for t in tags_ia if t not in tags_existants]
        if ext_tag and ext_tag not in tags_finaux:
            tags_finaux = [ext_tag] + tags_finaux

        # Liste fermée (prompts A3) : la catégorie de l'IA est ramenée à la liste ; l'originale, si elle
        # diffère, est gardée dans `categorie_origine` (comme pour le regroupement des fiches existantes).
        categorie_ia = data.get("categorie")
        categorie = categories.ramener(categorie_ia, await categories.valides_en_plus(db))
        origine = categorie_ia.strip() if isinstance(categorie_ia, str) and categorie_ia.strip() != categorie else None
        sous_categorie = data.get("sous_categorie")
        # Règle de classement `fixe` (ex. doc des applications) : l'IA ne touche ni à la catégorie
        # ni aux tags — résumé, entités, mots-clés restent les siens.
        regle = await regles_classement.regle_pour(db, doc.chemin)
        if regle is not None and regle.classement == "fixe":
            fm = (doc.tika_metadata or {}).get("front_matter") or {}
            appli = regles_classement.en_tag(fm["appli"]) if isinstance(fm, dict) and fm.get("appli") else ""
            impose = regles_classement.classement_fixe(regle, doc.chemin, {**data, "categorie": categorie},
                                                       ext_tag, [appli])
            if impose["categorie"] != categorie:
                origine = None      # catégorie choisie par la règle, pas une correspondance
            categorie, sous_categorie, tags_finaux = impose["categorie"], impose["sous_categorie"], impose["tags"]
        if doc.source == SOURCE_PLAUD:      # une réunion est une réunion, quel qu'en soit le sujet
            categorie, origine = categories.REUNION, None
        return {"categorie": categorie, "origine": origine, "sous_categorie": sous_categorie, "tags": tags_finaux}

    async def _ecrire_metadonnees(self, doc: Document, data: dict, modele: str, classement: dict,
                                  existing_meta: MetadonneeIA | None, db: AsyncSession) -> MetadonneeIA:
        """Écrit (ou met à jour) la fiche IA, sans écraser les champs corrigés à la main."""
        categorie, origine = classement["categorie"], classement["origine"]
        sous_categorie, tags_finaux = classement["sous_categorie"], classement["tags"]
        if existing_meta:
            # Champs corrigés à la main (B7 ; la catégorie depuis A3a) : un nouvel enrichissement ne
            # les écrase plus — la valeur de l'utilisateur reste, l'IA remplit le reste.
            valeurs = corrections.valeurs_a_ecrire(existing_meta, {
                "categorie": categorie, "categorie_origine": origine, "sous_categorie": sous_categorie,
                "tags": tags_finaux, "resume": data.get("resume"), "langue": data.get("langue"),
                "entites": _entites(data), "mots_cles": data.get("mots_cles") or [],
                "niveau_confidentialite": _niveau_conf(data.get("niveau_confidentialite")),
                "modele_utilise": modele,
            })
            for champ, valeur in valeurs.items():
                setattr(existing_meta, champ, valeur)
            meta = existing_meta
        else:
            meta = MetadonneeIA(
                document_id=doc.id,
                categorie=categorie,
                categorie_origine=origine,
                sous_categorie=sous_categorie,
                tags=tags_finaux,
                resume=data.get("resume"),
                langue=data.get("langue"),
                entites=_entites(data),
                mots_cles=data.get("mots_cles") or [],
                niveau_confidentialite=_niveau_conf(data.get("niveau_confidentialite")),
                modele_utilise=modele,
            )
            db.add(meta)
        await db.flush()
        return meta
