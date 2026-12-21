"""
Service Extraction — Pipeline complet fichier → DB
====================================================
Orchestre : hash SHA256 → Tika → DB → enrichissement IA → embeddings.

Flux (nouveau fichier) :
  1. Calcul hash + détection doublon (même hash → skip)
  2. Détection version (même chemin + hash différent → archiver + mettre à jour)
  3. Insertion dans documents (statut=pending)
  4. Appel Tika → texte + métadonnées
  5. Mise à jour documents (statut=extracted)
  6. Enrichissement IA via Ollama (catégorie, tags, résumé...)
  7. Génération embeddings par chunks
  8. Statut final = enriched
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import get_settings
from logger import get_logger
from models.document import Document
from models.metadata import MetadonneeIA
from models.version import Version
from services import (
    clamav_service,
    classement_echecs,
    corrections,
    front_matter,
    regles_classement,
    transcription_service,
)
from services.extraction_ia import (  # noqa: F401 — ré-exportés : d'autres modules et des tests les importent ici
    EnrichissementMixin,
    _enrichissement_exploitable,
    _entites,
    _niveau_conf,
)
from services.extraction_ocr import (  # noqa: F401
    _IMAGE_EXTS,
    _OCR_EXTS,
    _OCR_MAX_PAGES,
    _OCR_MODEL,
    _SENTINELLE_AUCUN_TEXTE,
    _VISION_MAX_AVIS_VIDES,
    VisionMixin,
    _rasteriser_pdf,
)
from services.extraction_texte import (  # noqa: F401
    CLES_CONTENU_TIKA,
    TEXTE_MAX,
    _contenu_tika,
    _sans_nul,
    _sans_nul_profond,
)
from services.extraction_versions import (  # noqa: F401
    ARCHIVES_GARDEES,
    MARQUE_ANCIEN_RESUME,
    VersionsMixin,
    _archiver_texte,
    _dossier_archives,
    _purger_archives,
    lire_archive,
)
from services.extraction_zip import ArchiveRefusee, ZipMixin  # noqa: F401
from utils.hash_utils import compute_sha256

log = get_logger(__name__)



settings = get_settings()

# Prompt de l'enrichissement : registre `services/prompts.py`, clé « enrichissement ».


# ─── Fichier rempli de zéros ──────────────────────────────────────────────────
# Relevé du 19/11/2026 : 353 fichiers du NAS (factures, relevés, docx…) gardaient leur taille
# d'origine mais ne contenaient plus QUE des octets nuls. Tika les lisait sans erreur (format non
# reconnu) et ils restaient « extracted » sans texte : une perte de données invisible. On les
# signale désormais en `error`, avec un message qui dit quoi faire. Le rattrapage de nuit reprend
# les erreurs chaque semaine : un fichier restauré est relu tout seul.
_BLOC_LECTURE = 1 << 20


def fichier_entierement_nul(chemin: Path) -> bool:
    """
    Vrai si le fichier a au moins un octet et ne contient QUE des octets nuls. Ne décode rien :
    s'arrête au premier octet non nul (un fichier sain coûte la lecture d'un bloc). Un fichier de
    taille zéro n'est PAS concerné (vide assumé, pas une perte). Un texte UTF-16 (un octet nul sur
    deux) n'est pas concerné non plus.
    """
    vu = False
    with open(chemin, "rb") as f:
        while bloc := f.read(_BLOC_LECTURE):
            if bloc.strip(b"\x00"):
                return False
            vu = True
    return vu


def message_fichier_nul(taille: int | None) -> str:
    taille_txt = f"{taille:,} octets".replace(",", " ") if taille else "sa taille d'origine"
    return (f"Fichier vide : il ne contient que des zéros ({taille_txt}). Son contenu a été perdu "
            "sur le support d'origine (NAS, disque). Restaurez-le depuis une sauvegarde : il sera "
            "relu automatiquement.")


async def _signaler_si_nul(doc: Document, chemin: Path) -> bool:
    """Pose `error` + message si le fichier n'est fait que de zéros. Rend True dans ce cas."""
    try:
        nul = await asyncio.to_thread(fichier_entierement_nul, chemin)
    except OSError:
        return False   # illisible : Tika dira pourquoi
    if not nul:
        return False
    doc.statut = "error"
    doc.erreur = message_fichier_nul(doc.taille_octets)
    doc.texte_extrait = None
    doc.date_derniere_extraction = datetime.now(tz=timezone.utc)
    log.warning("Fichier rempli de zéros — signalé en erreur", doc_id=str(doc.id), fichier=chemin.name,
                taille=doc.taille_octets)
    return True























def _original_utilisable(memes: list) -> "Document | None":
    """
    Parmi les fiches de même empreinte, celle dont une copie peut reprendre le contenu : une
    fiche aboutie (pas en erreur ni en attente — sinon la copie hériterait d'un échec et ne serait
    jamais retraitée), de préférence un original plutôt qu'une copie.
    """
    aboutis = [d for d in memes if d.statut in ("enriched", "extracted", "catalogued", "absent")]
    return next((d for d in aboutis if d.doublon_de is None), aboutis[0] if aboutis else None)














class ExtractionService(EnrichissementMixin, VisionMixin, VersionsMixin, ZipMixin):
    """Pipeline d'extraction et d'enrichissement de documents."""

    def __init__(self, tika_service, ollama_service, embedding_service):
        self.tika = tika_service
        self.ollama = ollama_service
        self.embeddings = embedding_service

    async def catalogue_media(
        self,
        *,
        chemin: str,
        nom: str,
        taille: int,
        source: str = "watch",
        date_modification: datetime | None = None,
        db: AsyncSession = None,
    ) -> str | None:
        """
        Catalogue léger d'un média (image/audio/vidéo) : crée l'entrée en base à
        partir des seules métadonnées (nom/taille/chemin), SANS télécharger le
        fichier ni lancer Tika/IA/embeddings — « indexation média raisonnée ».
        Dédupliqué par chemin. Statut = 'catalogued'.
        """
        import hashlib
        import mimetypes

        # Déjà catalogué/indexé au même emplacement → on ne recrée pas
        existing = (await db.execute(select(Document).where(Document.chemin == chemin))).scalar_one_or_none()
        if existing:
            return str(existing.id)

        ext = Path(nom).suffix.lstrip(".").lower()
        # Hash déterministe (chemin+taille) : pas de contenu téléchargé, mais champ non nul + dédup
        pseudo_hash = hashlib.sha256(f"{chemin}|{taille}".encode("utf-8")).hexdigest()

        doc = Document(
            chemin=chemin,
            nom=nom,
            extension=ext,
            type_mime=mimetypes.guess_type(nom)[0],
            hash_sha256=pseudo_hash,
            taille_octets=taille,
            date_modification_fichier=date_modification,
            statut="catalogued",
            source=source,
        )
        db.add(doc)
        await db.flush()
        log.info("Média catalogué (sans fetch)", nom=nom, taille=taille)
        return str(doc.id)

    async def extraire_contenu(
        self,
        doc: Document,
        file_path: Path,
        db: AsyncSession,
        *,
        recompute_hash: bool = True,
    ) -> bool:
        """
        Étape « contenu » (job `ia_contenu`) : lit le CONTENU d'un fichier et met à jour un document
        **déjà en base** (aucune nouvelle ligne → **zéro doublon**) — antivirus, hash, Tika, puis
        vision si Tika n'a rien rendu (image ou PDF scanné). Sert aussi à « Forcer l'analyse » d'un
        média catalogué ou d'un document extrait au texte vide. `file_path` = fichier local ou
        **temporaire** (fetch SMB, supprimé par l'appelant).

        N'enrichit pas et ne vectorise pas : ce sont les étapes suivantes, chacune avec SON modèle.
        Ne commite pas : l'appelant écrit le résultat ET met la suite en file dans la même
        transaction. Renvoie True s'il y a du texte ; fichier infecté → statut `error` + `erreur`
        posés, renvoie False.
        """
        log.info("Lecture du contenu (doc existant)", doc_id=str(doc.id), fichier=file_path.name)

        # Antivirus avant toute extraction.
        clean, signature, etat_av = await clamav_service.scan_file(str(file_path))
        doc.antivirus = etat_av
        if not clean:
            doc.statut = "error"
            doc.erreur = f"Menace détectée par l'antivirus : {signature}"
            await db.flush()
            log.warning("Fichier INFECTÉ — analyse annulée", doc_id=str(doc.id), signature=signature)
            return False

        # Vrai hash du contenu (le média catalogué portait un pseudo-hash chemin+taille) →
        # rend le doc dédupliquable ensuite. On garde l'ancien hash si le calcul échoue.
        if recompute_hash:
            try:
                doc.hash_sha256 = await asyncio.to_thread(compute_sha256, file_path)
            except Exception:  # noqa: BLE001
                pass
        try:
            doc.taille_octets = file_path.stat().st_size
        except OSError:
            pass

        # Fichier fait uniquement de zéros : contenu perdu, inutile d'appeler Tika.
        if await _signaler_si_nul(doc, file_path):
            await db.flush()
            return False

        # Extraction Tika (même logique que process_file, mais sur le doc existant).
        metadata_list = await self.tika.extract_metadata(file_path)
        metadata = metadata_list[0] if metadata_list else {}
        texte = _contenu_tika(metadata)
        type_mime = (metadata.get("Content-Type") or "").split(";")[0].strip()

        doc.texte_extrait = texte
        doc.tika_metadata = metadata
        doc.type_mime = type_mime or doc.type_mime
        doc.statut = "extracted"
        doc.erreur = None
        doc.date_derniere_extraction = datetime.now(tz=timezone.utc)
        await db.flush()

        # OCR / vision de secours : Tika n'a rien rendu → image ou PDF scanné.
        if not texte.strip() and (doc.extension or "").lower() in _OCR_EXTS:
            texte = _sans_nul(await self._ocr_fallback(file_path, doc.extension or ""))
            if texte.strip():
                doc.texte_extrait = texte
                await db.flush()

        log.info("Lecture du contenu terminée", doc_id=str(doc.id), statut=doc.statut, texte_len=len(texte))
        return bool(texte.strip())

    async def reprendre_contenu_stocke(self, doc: Document, db: AsyncSession) -> bool | None:
        """
        Rattrape un document resté SANS texte alors que Tika l'avait bien extrait : le contenu
        dormait dans `tika_metadata` sous une clé que le pipeline ne lisait pas (Tika 4). On le
        remet à sa place — sans retélécharger le fichier, sans rappeler Tika, et SANS IA :
        l'enrichissement et les embeddings suivent comme jobs distincts (`ia_enrich`, `ia_embed`).
        Renvoie True si le texte a été repris, None s'il n'y a rien à reprendre. Ne commite pas.
        """
        metadata = dict(doc.tika_metadata or {})
        texte = _contenu_tika(metadata)
        if (doc.texte_extrait or "").strip() or not texte.strip():
            return None

        doc.texte_extrait = texte
        doc.tika_metadata = metadata
        await db.flush()
        log.info("Texte repris des métadonnées Tika", doc_id=str(doc.id), texte_len=len(texte))
        return True



    async def _enregistrer_copie(self, original: Document, chemin: str, nom: str, file_path: Path,
                                 mtime_fichier: datetime | None, source: str,
                                 folder_tag: str | None, db: AsyncSession) -> Document:
        """
        Crée la fiche d'une COPIE : même contenu qu'`original`, autre emplacement. Elle reprend son
        texte et ses métadonnées IA, mais PAS ses embeddings : la recherche continue de renvoyer
        l'original une seule fois, et rien n'est recalculé.
        """
        stat = file_path.stat()
        meta = original.metadonnees_ia
        if original.statut == "catalogued":
            statut = "catalogued"
        else:
            statut = "enriched" if (meta and meta.categorie) else ("extracted" if original.texte_extrait else "catalogued")
        copie = Document(
            chemin=chemin, nom=nom, extension=Path(nom).suffix.lstrip(".").lower(),
            type_mime=original.type_mime, hash_sha256=original.hash_sha256, taille_octets=stat.st_size,
            date_modification_fichier=mtime_fichier or datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
            date_derniere_extraction=original.date_derniere_extraction,
            texte_extrait=original.texte_extrait, tika_metadata=original.tika_metadata,
            statut=statut, antivirus=original.antivirus, source=source,
            doublon_de=original.doublon_de or original.id,
        )
        db.add(copie)
        await db.flush()
        if meta is not None:
            tags = list(meta.tags or [])
            if folder_tag and folder_tag not in tags:
                tags.append(folder_tag)
            champs = dict(
                document_id=copie.id, categorie=meta.categorie, sous_categorie=meta.sous_categorie,
                tags=tags, resume=meta.resume, langue=meta.langue, mots_cles=meta.mots_cles,
                niveau_confidentialite=meta.niveau_confidentialite or "normal",
                modele_utilise=meta.modele_utilise,
            )
            # ⚠️ Ne PAS passer `entites=None` : SQLAlchemy l'écrirait comme le JSON `null`, et le
            # déclencheur de recherche (`jsonb_each`) refuse un non-objet → l'INSERT échouait
            # (vu en vérification sur PostgreSQL ; invisible sous SQLite). Absent = NULL SQL.
            if meta.entites is not None:
                champs["entites"] = meta.entites
            db.add(MetadonneeIA(**champs))
            await db.flush()
        log.info("Copie enregistrée (contenu déjà indexé)", doc_id=str(copie.id), original=str(copie.doublon_de),
                 fichier=nom, hash=original.hash_sha256[:8])
        return copie

    async def process_file(
        self,
        file_path: Path,
        source: str = "watch",
        db: AsyncSession = None,
        folder_tag: str | None = None,
        chemin_logique: str | None = None,
        mtime_fichier: datetime | None = None,
        differer_ia: bool = True,
        relance: bool = False,
    ) -> str:
        """
        Traite un fichier : extraction (Tika, antivirus, transcription, versions, copies), puis
        enrichissement et embeddings — en deux temps (plan lots IA, étape 3, `differer_ia`).

        Args:
            file_path: Chemin vers le fichier **à lire** (peut être un temporaire)
            source: Origine du fichier (watch | upload | drag_drop)
            db: Session DB async
            chemin_logique: chemin à ENREGISTRER s'il diffère du fichier lu — cas SMB, où le
                contenu est rapatrié dans `/tmp` mais doit être indexé sous `smb://hote/partage/…`.
                ⚠️ Sans lui, la détection de version (étape 2, « même chemin, contenu différent »)
                comparait au chemin du **temporaire** : elle ne matchait jamais, et modifier un
                fichier sur le NAS créait une **2ᵉ ligne** au même `chemin` au lieu d'une version.
            mtime_fichier: date de modification RÉELLE de la source (le temporaire porte la date
                du rapatriement, inexploitable pour détecter un changement au scan suivant).
            differer_ia: vrai (défaut) → AUCUN appel Ollama ici : le document reste `extracted` et
                un job `ia_enrich` (suivi de `ia_embed`) est mis en file dans la session de
                l'appelant, donc visible au commit de l'appelant. Chaque étape ne charge qu'un
                modèle ; la file les groupe. Faux → IA immédiate, comme avant (finalisation d'un
                scan : l'utilisateur attend sa fiche).
            relance: « Relancer l'extraction » : la fiche de ce fichier est re-extraite même si son contenu
                n'a pas changé. Sans lui, la garde « hash identique » s'arrêtait là et le document
                restait `pending` pour toujours.

        Returns:
            ID (str) du document créé ou existant (si doublon)
        """
        log.info("Traitement fichier", fichier=file_path.name, source=source)

        # 1. Hash SHA256 — doublon exact (même contenu, peu importe le chemin).
        #    Lecture/hash déportés en thread : sinon la lecture synchrone d'un gros
        #    fichier bloquerait l'event loop (API gelée pendant l'indexation).
        hash_sha256 = await asyncio.to_thread(compute_sha256, file_path)
        chemin_absolu = chemin_logique or str(file_path.resolve())
        nom_fichier = Path(chemin_logique).name if chemin_logique else file_path.name

        doc = await self._fiche_a_relancer(db, chemin_absolu, hash_sha256) if relance else None
        if doc is not None:
            return await self._traiter_fiche(doc, file_path, folder_tag, chemin_absolu, nom_fichier, db, differer_ia)

        deja = await self._fiche_existante(file_path, source, db, hash_sha256, chemin_absolu, nom_fichier,
                                           mtime_fichier, folder_tag)
        if deja is not None:
            return deja

        # 2-3. Version d'une fiche au même chemin, ou nouvelle fiche.
        deja, doc, version_archivee, ancien_resume = await self._fiche_a_traiter(
            file_path, source, db, hash_sha256, chemin_absolu, nom_fichier, mtime_fichier)
        if deja is not None:
            return deja
        return await self._traiter_fiche(doc, file_path, folder_tag, chemin_absolu, nom_fichier, db, differer_ia,
                                         version_archivee, ancien_resume)

    async def _fiche_a_relancer(self, db: AsyncSession, chemin_absolu: str, hash_sha256: str) -> Document | None:
        """La fiche de CE fichier, au contenu inchangé (modifié depuis : chemin normal, donc une version)."""
        return (await db.execute(
            select(Document).options(selectinload(Document.metadonnees_ia))
            .where(Document.chemin == chemin_absolu, Document.hash_sha256 == hash_sha256).limit(1)
        )).scalars().first()

    async def _traiter_fiche(self, doc: Document, file_path: Path, folder_tag: str | None, chemin_absolu: str,
                             nom_fichier: str, db: AsyncSession, differer_ia: bool,
                             version_archivee: Version | None = None, ancien_resume: str | None = None) -> str:
        """Extraction et orientation d'une fiche ; un échec est écrit sur la fiche (statut `error`). Rend son id."""
        doc_id = str(doc.id)
        await self._preparer_fiche(doc, doc_id, folder_tag, chemin_absolu, db)

        try:
            if await self._extraire_et_orienter(doc, doc_id, file_path, chemin_absolu, nom_fichier, db,
                                                differer_ia, version_archivee, ancien_resume):
                return doc_id   # infecté / fichier nul : ni flush final ni journal « Traitement terminé »
        except Exception as e:
            doc.statut = "error"
            doc.erreur = str(e)
            log.error("Erreur pipeline extraction", doc_id=doc_id, erreur=str(e), exc_info=True)

        await db.flush()
        log.info("Traitement terminé", doc_id=doc_id, statut=doc.statut)
        return doc_id

    async def _fiche_existante(self, file_path: Path, source: str, db: AsyncSession, hash_sha256: str,
                               chemin_absolu: str, nom_fichier: str, mtime_fichier: datetime | None,
                               folder_tag: str | None) -> str | None:
        """Le CONTENU existe-t-il déjà ? Rend l'id de la fiche à renvoyer, ou None s'il faut traiter ce fichier."""
        # Un même contenu peut exister en PLUSIEURS fiches (copies, page Doublons) : on les lit
        # toutes. `scalar_one_or_none` plantait dès la 2ᵉ (53 échecs par synchro, 09/10/2026).
        memes = (await db.execute(
            select(Document).options(selectinload(Document.metadonnees_ia))
            .where(Document.hash_sha256 == hash_sha256).order_by(Document.date_import)
        )).scalars().all()
        if not memes:
            return None
        ici = next((d for d in memes if d.chemin == chemin_absolu), None)
        if ici is not None:
            # Même emplacement, même contenu : rien à refaire, on rafraîchit seulement la date.
            if mtime_fichier and ici.date_modification_fichier != mtime_fichier:
                ici.date_modification_fichier = mtime_fichier
                await db.flush()
            log.info("Fichier inchangé (hash identique) — ré-extraction évitée",
                     fichier=file_path.name, hash=hash_sha256[:8])
            return str(ici.id)
        original = _original_utilisable(memes)
        if source == "watch" and original is not None:
            # Source surveillée : on ENREGISTRE l'emplacement de la copie. Avant, on la sautait
            # sans rien noter → redécouverte, retéléchargée et recomptée « nouvelle » à chaque
            # synchro (6 692 fichiers toutes les heures). Ni Tika, ni IA, ni embeddings.
            copie = await self._enregistrer_copie(
                original, chemin_absolu, nom_fichier, file_path, mtime_fichier, source, folder_tag, db)
            return str(copie.id)
        if original is not None or source != "watch":
            # Dépôt manuel (upload, glisser-déposer) : dédoublonnage inchangé, pas de 2ᵉ fiche.
            log.info("Document déjà indexé (doublon)", hash=hash_sha256[:8], doc_id=str(memes[0].id))
            return str((original or memes[0]).id)
        # Sinon : seules des fiches en erreur / en attente portent ce contenu → on traite ce
        # fichier normalement, il n'y a rien d'abouti à reprendre.
        return None

    async def _fiche_a_traiter(self, file_path: Path, source: str, db: AsyncSession, hash_sha256: str,
                               chemin_absolu: str, nom_fichier: str,
                               mtime_fichier: datetime | None) -> tuple[str | None, Document, Version | None, str | None]:
        """
        Fiche à traiter : nouvelle version d'une fiche au MÊME chemin, ou nouvelle fiche (statut `pending`).
        Rend `(id_deja_traite, doc, version_archivee, ancien_resume)` ; `id_deja_traite` est non nul quand le
        contenu du fichier au même chemin est IDENTIQUE (rien à refaire).
        """
        # 2. Détection version — même chemin, contenu différent
        result = await db.execute(
            select(Document)
            .options(selectinload(Document.metadonnees_ia))
            .where(Document.chemin == chemin_absolu)
        )
        existing_same_path = result.scalar_one_or_none()

        # 🛡️ Garde anti-effacement (audit 03/09/2026) : si un document au MÊME chemin existe déjà
        # avec le MÊME hash, le contenu est IDENTIQUE — le fichier a seulement changé de DATE
        # (sauvegarde/restore/touch/heure d'été côté NAS). NE PAS le re-extraire : `_update_version`
        # supprimerait `metadonnees_ia` et remettrait le statut à `extracted`, effaçant catégorie,
        # tags et résumé pour rien (c'est ce qui a fait bondir « Relancer l'IA » de 150 à 1226).
        # On se contente de rafraîchir la date stockée pour que la synchro ne le re-détecte plus.
        if existing_same_path and existing_same_path.hash_sha256 == hash_sha256:
            maj_date = bool(mtime_fichier) and existing_same_path.date_modification_fichier != mtime_fichier
            if maj_date:
                existing_same_path.date_modification_fichier = mtime_fichier
                await db.flush()
            log.info("Fichier inchangé (hash identique) — ré-extraction évitée",
                     fichier=file_path.name, hash=hash_sha256[:8], date_maj=maj_date)
            return str(existing_same_path.id), existing_same_path, None, None

        version_archivee: Version | None = None
        ancien_resume: str | None = None

        if existing_same_path:
            log.info(
                "Nouvelle version détectée",
                fichier=file_path.name,
                ancien_hash=existing_same_path.hash_sha256[:8],
                nouveau_hash=hash_sha256[:8],
            )
            # Sauvegarder l'ancien résumé avant suppression des métadonnées
            if existing_same_path.metadonnees_ia:
                ancien_resume = existing_same_path.metadonnees_ia.resume
            doc, version_archivee = await self._update_version(
                existing_same_path, hash_sha256, file_path, db, mtime_fichier=mtime_fichier
            )
        else:
            # 3. Nouveau document — insertion en DB (statut=pending)
            stat = file_path.stat()
            doc = Document(
                chemin=chemin_absolu,
                nom=nom_fichier,
                extension=Path(nom_fichier).suffix.lstrip(".").lower(),
                hash_sha256=hash_sha256,
                taille_octets=stat.st_size,
                date_modification_fichier=mtime_fichier or datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
                statut="pending",
                source=source,
            )
            db.add(doc)
            await db.flush()
            log.info("Document créé", doc_id=str(doc.id), fichier=file_path.name)
        return None, doc, version_archivee, ancien_resume

    async def _preparer_fiche(self, doc: Document, doc_id: str, folder_tag: str | None, chemin_absolu: str,
                              db: AsyncSession) -> None:
        """Étiquette du dossier et règle de classement par emplacement, posées AVANT l'IA."""
        # Pré-créer metadonnees_ia avec le folder_tag dès l'upload (avant l'IA)
        if folder_tag:
            existing_meta = (await db.execute(
                select(MetadonneeIA).where(MetadonneeIA.document_id == doc.id)
            )).scalar_one_or_none()
            if not existing_meta:
                db.add(MetadonneeIA(
                    document_id=doc.id,
                    tags=[folder_tag],
                    niveau_confidentialite="normal",
                ))
                await db.flush()
                log.info("Tag dossier pré-appliqué", doc_id=doc_id, tag=folder_tag)

        # Règle de classement par emplacement (ex. zone de dépôt « Docs-applications ») : posée
        # AVANT l'IA, et reposée à chaque nouvelle version (`_update_version` a retiré la fiche).
        regle = await regles_classement.regle_pour(db, chemin_absolu)
        if regle is not None:
            await regles_classement.appliquer(db, doc, regle)

    async def _extraire_et_orienter(self, doc: Document, doc_id: str, file_path: Path, chemin_absolu: str,
                                    nom_fichier: str, db: AsyncSession, differer_ia: bool,
                                    version_archivee: Version | None, ancien_resume: str | None) -> bool:
        """Antivirus, extraction, transcription puis aiguillage de l'IA. Rend True si le traitement s'arrête
        là (fichier infecté ou nul, transcription en boucle : l'appelant renvoie l'id sans flush final ni
        journal de fin)."""
        if await self._antivirus_ou_nul(doc, doc_id, file_path, db):
            return True
        texte = await self._extraire_tika(doc, file_path, db)
        # Profil du partage (plan partages, étape 7) : « sans IA » ou « catalogue » → Tika seul (texte
        # et étiquettes), ni transcription, ni enrichissement, ni vecteurs. Seul le chemin automatique
        # (`differer_ia`) le lit : un scan finalisé à la main garde son IA immédiate.
        ia_permise = not differer_ia or await self._ia_permise(db, chemin_absolu)
        try:
            texte = await self._transcrire_audio(doc, doc_id, file_path, texte, ia_permise, db)
        except transcription_service.TranscriptionEnBoucle as exc:
            doc.statut, doc.erreur, doc.texte_extrait = "error", str(exc), None   # Paramètres › documents en erreur
            log.warning("Transcription en boucle — document signalé en erreur", doc_id=doc_id, fichier=file_path.name)
            await db.flush()
            return True
        await self._orienter_ia(doc, doc_id, nom_fichier, texte, ia_permise, differer_ia, version_archivee,
                                ancien_resume, db)
        return False

    async def _antivirus_ou_nul(self, doc: Document, doc_id: str, file_path: Path, db: AsyncSession) -> bool:
        """Vrai si le fichier est refusé : infecté (statut `error`) ou fait uniquement de zéros."""
        # 3bis. Antivirus — refuse les fichiers infectés AVANT toute extraction/indexation
        clean, signature, etat_av = await clamav_service.scan_file(str(file_path))
        doc.antivirus = etat_av
        if not clean:
            doc.statut = "error"
            doc.erreur = f"Menace détectée par l'antivirus : {signature}"
            await db.flush()
            log.warning("Fichier INFECTÉ — non indexé", doc_id=doc_id, fichier=file_path.name, signature=signature)
            return True

        # 3ter. Fichier fait uniquement de zéros : contenu perdu, inutile d'appeler Tika.
        if await _signaler_si_nul(doc, file_path):
            await db.flush()
            return True
        return False

    async def _extraire_tika(self, doc: Document, file_path: Path, db: AsyncSession) -> str:
        """4. Extraction Tika : texte, métadonnées, type MIME et en-tête des Markdown d'applications."""
        metadata_list = await self.tika.extract_metadata(file_path)
        metadata = metadata_list[0] if metadata_list else {}

        texte = _contenu_tika(metadata)
        type_mime = (metadata.get("Content-Type") or "").split(";")[0].strip()

        # En-tête des Markdown déposés par les applications (appli / version / titre) : lu sur
        # le fichier brut, retiré du texte indexé, rangé dans `tika_metadata.front_matter`.
        en_tete = await self._lire_en_tete(file_path, doc.extension)
        if en_tete is not None:
            fm, corps = en_tete
            texte = _sans_nul(corps)
            metadata = {**metadata, "front_matter": fm}
            if fm.get("appli"):
                await self._ajouter_tags(db, doc, [regles_classement.en_tag(fm["appli"])])

        doc.texte_extrait = texte
        doc.tika_metadata = metadata
        doc.type_mime = type_mime or None
        doc.statut = "extracted"
        doc.date_derniere_extraction = datetime.now(tz=timezone.utc)
        await db.flush()
        return texte

    async def _transcrire_audio(self, doc: Document, doc_id: str, file_path: Path, texte: str, ia_permise: bool,
                                db: AsyncSession) -> str:
        """Transcription audio : Tika ne rend pas la parole → on transcrit (parole → texte) via le serveur
        configuré, pour rendre l'audio recherchable comme un document texte. Rend le texte à utiliser."""
        if ia_permise and not texte.strip() and (doc.extension or "").lower() in transcription_service.AUDIO_EXTENSIONS \
                and transcription_service.is_enabled():
            try:
                texte = _sans_nul(await transcription_service.transcribe(file_path))
            except transcription_service.TranscriptionEnBoucle:
                raise   # à signaler : un document sans texte passerait inaperçu
            except transcription_service.TranscriptionError as exc:
                log.warning("Transcription audio échouée", doc_id=doc_id, fichier=file_path.name, erreur=str(exc))
            if texte.strip():
                doc.texte_extrait = texte
                await db.flush()
                log.info("Audio transcrit", doc_id=doc_id, fichier=file_path.name, nb_chars=len(texte))
        return texte

    async def _orienter_ia(self, doc: Document, doc_id: str, nom_fichier: str, texte: str, ia_permise: bool,
                           differer_ia: bool, version_archivee: Version | None, ancien_resume: str | None,
                           db: AsyncSession) -> None:
        """5-7. Aiguille l'IA : coupée par le profil du partage, repoussée en jobs d'étape, ou immédiate."""
        if texte.strip() and not ia_permise:
            doc.statut = "extracted"
            log.info("IA coupée par le profil du partage", doc_id=doc_id, fichier=nom_fichier)
        elif texte.strip() and differer_ia:
            # 5-7. L'IA est repoussée dans des jobs d'étape (un modèle chacun). La fiche IA
            # obsolète d'une version précédente vient d'être retirée : on garde son résumé
            # dans la ligne de version (cf. MARQUE_ANCIEN_RESUME) pour `ia_enrich`.
            doc.statut = "extracted"
            params = {"document_id": doc_id, "embed": True, "cible": doc.nom}
            if version_archivee is not None:
                if ancien_resume:
                    version_archivee.diff_resume = MARQUE_ANCIEN_RESUME + ancien_resume
                await db.flush()
                params["version_id"] = str(version_archivee.id)
            await self._mettre_ia_en_file(db, doc_id, params)
        elif texte.strip():
            # 5-7. IA immédiate (finalisation d'un scan) : enrichissement, diff résumé, embeddings.
            # Un incident passager ne met pas le document en erreur : voir `_ia_immediate`.
            await self._ia_immediate(doc, texte, db, doc_id, version_archivee, ancien_resume)
        else:
            doc.statut = "extracted"  # aucun texte → rien à enrichir

    async def _ia_immediate(self, doc: Document, texte: str, db: AsyncSession, doc_id: str,
                            version_archivee, ancien_resume, cible: str | None = None) -> None:
        """
        IA immédiate (`differer_ia=False`, finalisation d'un scan) : enrichissement, résumé des changements,
        embeddings. Sur un incident PASSAGER (`EchecPassager` : carte saturée, passerelle qui coupe), le
        document n'est PAS mis en `error` : il reste `extracted` (ou `enriched` si la fiche est déjà
        écrite) et la suite part en file comme dans le chemin différé (`ia_enrich`, ou `ia_embed` si seul
        le calcul des vecteurs a échoué — l'enrichissement n'est pas refait). Le worker la reportera
        lui-même si l'incident dure. Toute autre erreur reste une erreur du document.
        """
        enrich_ok = False
        try:
            enrich_ok = await self._enrich(doc, texte, db, lever_passager=True)
            if version_archivee is not None:
                await self._generate_diff_resume(version_archivee, ancien_resume, texte, db)
            await self.embeddings.embed_document(doc_id, texte, db)
            # « enrichi » seulement si l'IA a produit des métadonnées, sinon « extracted » (re-enrichissable).
            doc.statut = "enriched" if enrich_ok else "extracted"
        except classement_echecs.EchecPassager as e:
            log.warning("IA immédiate interrompue par un incident passager — suite mise en file",
                        doc_id=doc_id, motif=e.resume, enrichi=enrich_ok)
            doc.statut = "enriched" if enrich_ok else "extracted"
            params: dict = {"document_id": doc_id, "cible": cible or doc.nom}
            if enrich_ok:
                await self._mettre_ia_en_file(db, doc_id, params, type_job="ia_embed")
                return
            params["embed"] = True
            if version_archivee is not None:
                if ancien_resume:
                    version_archivee.diff_resume = MARQUE_ANCIEN_RESUME + ancien_resume
                await db.flush()
                params["version_id"] = str(version_archivee.id)
            await self._mettre_ia_en_file(db, doc_id, params)

    @staticmethod
    async def _ia_permise(db: AsyncSession, chemin: str) -> bool:
        """Le profil du partage de `chemin` laisse-t-il passer l'IA ? (`complet` hors SMB.)"""
        from models.source import PROFIL_COMPLET
        from services import sources_partages
        return await sources_partages.profil_du_chemin(db, chemin) == PROFIL_COMPLET

    @staticmethod
    async def _mettre_ia_en_file(db: AsyncSession, doc_id: str, params: dict, type_job: str = "ia_enrich") -> None:
        """Met `ia_enrich` (ou `type_job`) en file dans la session de l'appelant (rejouable : jamais deux jobs en attente).

        Dans un SAVEPOINT : une erreur de mise en file ne doit pas invalider la transaction de
        l'appelant (sur PostgreSQL, le flush suivant échouerait et tout le lot avec). Le document
        reste alors `extracted` sans job — « Relancer l'IA » (lot de ré-enrichissement) le rattrape."""
        from services import (
            job_handlers,  # import local : job_handlers dépend du worker
        )
        try:
            async with db.begin_nested():
                await job_handlers.enfiler_suivant(db, type_job, doc_id, params)
        except Exception as e:  # noqa: BLE001 — la mise en file est secondaire, jamais fatale au document
            log.error("Mise en file de l'enrichissement impossible", doc_id=doc_id, erreur=str(e))

    @staticmethod
    async def _lire_en_tete(file_path: Path, extension: str | None) -> tuple[dict, str] | None:
        """(en-tête, corps) d'un Markdown qui porte un en-tête `appli/version/titre` ; None sinon.

        Lu sur le fichier BRUT (Tika peut reformater) et jamais bloquant : fichier trop gros,
        illisible ou sans en-tête → None, l'import continue comme avant."""
        if (extension or "").lower() not in front_matter.EXTENSIONS:
            return None
        try:
            if file_path.stat().st_size > 5 * 1024 * 1024:
                return None
            brut = await asyncio.to_thread(file_path.read_text, encoding="utf-8", errors="replace")
        except OSError as e:
            log.warning("En-tête Markdown illisible — ignoré", fichier=file_path.name, erreur=str(e))
            return None
        fm, corps = front_matter.lire(brut)
        if fm is None:
            if brut.lstrip("﻿").startswith("---"):
                log.info("En-tête Markdown non conforme — ignoré", fichier=file_path.name)
            return None
        return fm, corps

    @staticmethod
    async def _ajouter_tags(db: AsyncSession, doc: Document, tags: list[str]) -> None:
        """Ajoute des tags à la fiche IA du document (créée si absente), sans doublon."""
        tags = [t for t in tags if t]
        if not tags:
            return
        meta = (await db.execute(select(MetadonneeIA).where(MetadonneeIA.document_id == doc.id))).scalar_one_or_none()
        if meta is None:
            db.add(MetadonneeIA(document_id=doc.id, tags=tags, niveau_confidentialite="normal"))
        elif "tags" not in corrections.manuels(meta):   # étiquettes corrigées à la main (B7) : intouchées
            meta.tags = regles_classement.fusionner(meta.tags or [], tags)
        await db.flush()









