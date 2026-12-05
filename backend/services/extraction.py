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

from services.ollama_service import avec_usage  # usage IA déclaré (prompts A3b)
import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import get_settings
from logger import get_logger
from models.document import Document
from services import categories, clamav_service, corrections, classement_echecs, front_matter, ia_echecs, prompts, regles_classement, \
    transcription_service
from models.embedding import Embedding
from models.fait_document import FaitDocument
from models.metadata import MetadonneeIA
from models.version import Version
from utils.hash_utils import compute_sha256
from utils.json_ia import lire_objet

log = get_logger(__name__)


class ArchiveRefusee(Exception):
    """Archive (ZIP) refusée avant toute lecture : infectée, ou non examinée par l'antivirus."""

    def __init__(self, message: str, infecte: bool = False):
        super().__init__(message)
        self.infecte = infecte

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


# ─── OCR / vision de secours (Phase 2) ────────────────────────────────────────
# Quand Tika ne rend aucun texte (image, PDF scanné), on tente une transcription via un
# modèle vision Ollama (glm-ocr). Les PDF sont rastérisés page par page (pymupdf).
_IMAGE_EXTS = {"jpg", "jpeg", "png", "gif", "bmp", "webp", "tif", "tiff"}
_OCR_EXTS = _IMAGE_EXTS | {"pdf"}
_OCR_MODEL = "glm-ocr:latest"
_VISION_MAX_AVIS_VIDES = 2  # modèles interrogés au plus quand tout revient vide
_OCR_MAX_PAGES = 10  # plafond de pages OCR par PDF (coût vision élevé)
# Consigne UNIQUE de la vision : une seule demande par image ou par page (plan lots IA, étape 2).
# Avant : une passe « transcription » puis, si rien n'en sortait, une seconde passe « description »
# sur toutes les pages — un PDF de photos coûtait 20 appels à la carte partagée. Choix de la
# consigne :
#  - la transcription passe EN PREMIER, et la description n'est demandée que « s'il n'y a aucune
#    écriture » : une page de texte reste transcrite à l'identique (pas de commentaire parasite) ;
#  - on n'impose PLUS de répondre « (aucun texte) » : sur une photo, le modèle doit directement
#    décrire. S'il écrit quand même la sentinelle (seule, ou suivie d'une description), `_propre`
#    la retire ; seule une réponse sans rien d'autre est jugée vide ;
#  - la description est bornée (3 à 5 phrases, factuelle, rien d'inventé) pour rester exploitable
#    par l'enrichissement (catégorie / tags / résumé) sans noyer un vrai texte.
# Texte de la consigne : registre `services/prompts.py`, clé « vision ».
# Sentinelle que les anciennes consignes imposaient : le modèle la produit encore parfois.
_SENTINELLE_AUCUN_TEXTE = re.compile(r"[(\[]\s*aucun\s+texte\s*[)\]]", re.IGNORECASE)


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


def _sans_nul(t: str) -> str:
    """
    Retire l'octet NUL (\\x00) — refusé par PostgreSQL dans une colonne `text` — ainsi que les
    autres caractères de contrôle C0 (hors \\t \\n \\r) que Tika produit parfois sur des binaires.
    Sans ça, l'écriture de `texte_extrait` échoue (asyncpg UntranslatableCharacterError).
    """
    if not t:
        return t
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", t)


def _sans_nul_profond(valeur):
    """`_sans_nul` appliqué à toutes les chaînes d'une structure (dict, liste), clés comprises."""
    if isinstance(valeur, str):
        return _sans_nul(valeur)
    if isinstance(valeur, list):
        return [_sans_nul_profond(v) for v in valeur]
    if isinstance(valeur, dict):
        return {_sans_nul(k) if isinstance(k, str) else k: _sans_nul_profond(v) for k, v in valeur.items()}
    return valeur


# Clé du texte dans la réponse `/rmeta` : `X-TIKA:content` jusqu'à Tika 3, `tk:content` depuis
# Tika 4. L'image `apache/tika:latest-full` est passée en 4.0.0 sans prévenir : le texte arrivait,
# mais sous un nom que personne ne lisait → documents « extraits » à vide, donc jamais analysés
# par l'IA ni recherchables (457 en prod, constat du 09/10/2026).
CLES_CONTENU_TIKA = ("X-TIKA:content", "tk:content")


# Au-delà, le texte est TRONQUÉ. La colonne de recherche plein texte (`documents.tsv`, générée)
# est limitée à 1 Mo : un texte de 1,8 Mo faisait échouer l'INSERT (« string is too long for
# tsvector »), puis le traitement de l'erreur échouait à son tour sur la transaction annulée —
# le document n'était jamais indexé (`sgt-map.txt`, 09/10/2026). Et un tel texte, ce sont des
# milliers de morceaux à vectoriser pour un fichier de codes ou un journal.
TEXTE_MAX = 800_000

# Plan lots IA, étape 3. Quand une nouvelle version d'un fichier arrive, sa fiche IA obsolète est
# supprimée (`_update_version`) alors que l'ancien résumé sert encore à décrire les changements —
# or ce résumé est maintenant produit plus tard, par le job `ia_enrich` (un autre modèle, un autre
# moment). On le met donc à l'abri DANS LA LIGNE DE VERSION (colonne `diff_resume`, qui recevra de
# toute façon le résumé des changements), précédé de cette marque : ni extrait de contenu dans les
# paramètres du job, ni nouvelle colonne. `ia_enrich` le lit puis l'écrase ; si l'étape n'a jamais
# lieu, l'API des versions masque la marque (jamais montrée comme un « résumé des changements »).
MARQUE_ANCIEN_RESUME = "\u2063ancien-resume\u2063"


def _contenu_tika(metadata: dict) -> str:
    """RETIRE le texte des métadonnées Tika (quelle que soit la clé) et le renvoie nettoyé, borné."""
    texte = ""
    for cle in CLES_CONTENU_TIKA:
        valeur = metadata.pop(cle, None)
        if isinstance(valeur, str) and valeur.strip() and not texte:
            texte = valeur
    texte = _sans_nul(texte)
    # Les AUTRES métadonnées aussi : un PDF peut porter un NUL dans son titre ou son auteur, et
    # PostgreSQL refuse `\u0000` dans du JSONB → la fiche échouait (« UntranslatableCharacterError »,
    # puis « transaction annulée »), alors que Tika avait fait tout l'OCR (09/10/2026).
    for cle, valeur in list(metadata.items()):
        metadata[cle] = _sans_nul_profond(valeur)
    if len(texte) > TEXTE_MAX:
        metadata["matotheque:texte_tronque"] = {"longueur_origine": len(texte), "conserve": TEXTE_MAX}
        log.warning("Texte tronqué (trop long pour l'index de recherche)",
                    longueur_origine=len(texte), conserve=TEXTE_MAX)
        texte = texte[:TEXTE_MAX]
    return texte


def _original_utilisable(memes: list) -> "Document | None":
    """
    Parmi les fiches de même empreinte, celle dont une copie peut reprendre le contenu : une
    fiche aboutie (pas en erreur ni en attente — sinon la copie hériterait d'un échec et ne serait
    jamais retraitée), de préférence un original plutôt qu'une copie.
    """
    aboutis = [d for d in memes if d.statut in ("enriched", "extracted", "catalogued", "absent")]
    return next((d for d in aboutis if d.doublon_de is None), aboutis[0] if aboutis else None)


ARCHIVES_GARDEES = 5   # textes de versions remplacées conservés par document (les plus récents)


def _dossier_archives(doc_id: str) -> Path:
    return Path(settings.storage_versions) / doc_id


def _archiver_texte(doc_id: str, numero: int, texte: str | None) -> str | None:
    """Écrit le texte de la version remplacée sous `storage/versions/<doc>/v<n>.txt` (None si rien à
    garder ou si l'écriture échoue : l'archive est un plus, jamais une raison d'arrêter l'import)."""
    if not texte:
        return None
    try:
        dossier = _dossier_archives(doc_id)
        dossier.mkdir(parents=True, exist_ok=True)
        chemin = dossier / f"v{int(numero)}.txt"
        chemin.write_text(texte, encoding="utf-8")
        return str(chemin)
    except OSError as e:
        log.warning("Archive de version non écrite", doc_id=doc_id, numero=numero, erreur=str(e))
        return None


async def _purger_archives(db: AsyncSession, doc_id) -> int:
    """Ne garde que les `ARCHIVES_GARDEES` archives les plus récentes du document ; rend le nombre purgé.
    La ligne `versions` reste (historique, empreinte, résumé des changements) : seul le texte part."""
    anciennes = (await db.execute(
        select(Version).where(Version.document_id == doc_id, Version.chemin_archive.is_not(None))
        .order_by(Version.numero_version.desc()).offset(ARCHIVES_GARDEES)
    )).scalars().all()
    for v in anciennes:
        try:
            Path(v.chemin_archive).unlink(missing_ok=True)
        except OSError as e:
            log.warning("Archive de version non supprimée", version_id=str(v.id), erreur=str(e))
        v.chemin_archive = None
    if anciennes:
        await db.flush()
    return len(anciennes)


def lire_archive(chemin_archive: str | None) -> str | None:
    """Texte d'une version archivée, uniquement s'il est bien SOUS le dossier des archives."""
    if not chemin_archive:
        return None
    racine = Path(settings.storage_versions).resolve()
    chemin = Path(chemin_archive).resolve()
    if racine not in chemin.parents or not chemin.is_file():
        return None
    return chemin.read_text(encoding="utf-8", errors="replace")


def _rasteriser_pdf(chemin: str, max_pages: int, dpi: int = 150) -> list[bytes]:
    """Rend les premières pages d'un PDF en PNG (bytes). Bloquant → à appeler via to_thread."""
    import fitz  # pymupdf

    pages: list[bytes] = []
    with fitz.open(chemin) as pdf:
        for i, page in enumerate(pdf):
            if i >= max_pages:
                break
            pages.append(page.get_pixmap(dpi=dpi).tobytes("png"))
    return pages


class ExtractionService:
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

    async def _ocr_fallback(self, file_path: Path, ext: str) -> str:
        """Usage « vision » déclaré à la passerelle pour tous les appels de l'OCR/description."""
        from services.ollama_service import usage_ia
        with usage_ia("vision"):
            return await self._ocr_fallback_sans_usage(file_path, ext)

    async def _ocr_fallback_sans_usage(self, file_path: Path, ext: str) -> str:
        """
        Texte de secours quand Tika ne rend rien : envoie l'image (ou chaque page rastérisée d'un
        PDF scanné) au modèle vision Ollama, en UNE demande par image/page — transcription du
        texte visible, sinon description (cf. clé « vision » de `services/prompts.py`). Robuste aux
        échecs (retourne "" si rien d'exploitable). Pages jointes par deux sauts de ligne.

        Un modèle ABSENT (404) ou une erreur définitive fait basculer sur le suivant (document entier
        rejoué) ; un incident PASSAGER (délai dépassé, 504…) lève `EchecPassager` sans appeler d'autre
        modèle (plan lots IA, étape 5). Un modèle qui
        répond VIDE sur toutes les pages fait essayer UN autre modèle, pas plus : sans cela, un
        modèle mal choisi (non-vision) laisserait tous les scans sans texte, en silence ; mais
        rejouer un document réellement vide sur chaque modèle installé chargerait autant de modèles
        sur la carte partagée pour un résultat qui ne viendra pas.
        """
        import base64

        from services import runtime_config

        ext = ext.lower()
        # Modèles vision à essayer : configuré pour l'usage « vision », puis fallback sur les
        # autres modèles vision INSTALLÉS (même famille). On garde le 1er qui répond sans erreur.
        candidats = await runtime_config.model_candidates("vision")
        if not candidats:
            candidats = [runtime_config.usage_model("vision") or runtime_config.effective("vision_model") or _OCR_MODEL]

        def _propre(t: str) -> str:
            t = (t or "").strip()
            if not t:
                return ""
            # Retire la sentinelle « (aucun texte) » (le modèle la répète parfois, seule ou avant
            # une description). S'il ne reste rien de significatif → pas de contenu exploitable.
            # Seule la forme entre parenthèses est retirée du texte rendu : une phrase légitime
            # contenant « aucun texte » reste intacte, et la mise en page de la transcription aussi.
            net = _SENTINELLE_AUCUN_TEXTE.sub("", t).strip()
            lache = re.sub(r"[(\[]?\s*aucun\s+texte\s*[)\]]?", "", t, flags=re.IGNORECASE)
            if len(re.sub(r"\s+", " ", lache).strip()) < 3:
                return ""
            return net

        try:
            if ext in _IMAGE_EXTS:
                images = [base64.b64encode(await asyncio.to_thread(file_path.read_bytes)).decode()]
            elif ext == "pdf":
                pages = await asyncio.to_thread(_rasteriser_pdf, str(file_path), _OCR_MAX_PAGES)
                images = [base64.b64encode(png).decode() for png in pages][:_OCR_MAX_PAGES]
            else:
                return ""

            vides = 0
            for model in candidats:
                try:
                    log.info("Vision (une passe)", fichier=file_path.name, nb_pages=len(images), modele=model)
                    morceaux: list[str] = []
                    for b64 in images:
                        t = _propre(await self.ollama.generate(prompts.texte("vision"), model=model, images=[b64],
                                                               rejouer_apres_attente=False))
                        if t:
                            morceaux.append(t)
                    if morceaux:
                        return "\n\n".join(morceaux).strip()
                    # Tout est vide : un second avis, un seul (cf. docstring).
                    vides += 1
                    if vides >= _VISION_MAX_AVIS_VIDES:
                        return ""
                    log.info("Vision — réponse vide partout, essai d'un autre modèle",
                             fichier=file_path.name, modele=model)
                except Exception as e:  # noqa: BLE001 — conduite selon la nature de l'échec
                    nature = classement_echecs.classer_echec(e)
                    if nature == classement_echecs.PASSAGER:
                        # Délai dépassé, 504, connexion… : AUCUN autre modèle (un de plus à charger sur une
                        # carte saturée). Le job `ia_contenu` est reporté par le worker.
                        raise classement_echecs.EchecPassager(
                            classement_echecs.decrire_echec(e), "la lecture d'images") from e
                    # Modèle absent OU erreur définitive : modèle suivant, comme avant l'étape 5.
                    log.warning("Vision — bascule modèle suivant", fichier=file_path.name, modele=model,
                                nature=nature, erreur=str(e))
        except classement_echecs.EchecPassager:
            raise                                            # à reporter, pas « rien d'exploitable »
        except Exception as e:  # noqa: BLE001 — la vision est un « best effort »
            log.warning("OCR fallback échoué", fichier=file_path.name, erreur=str(e))
        return ""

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

        deja = await self._fiche_existante(file_path, source, db, hash_sha256, chemin_absolu, nom_fichier,
                                           mtime_fichier, folder_tag)
        if deja is not None:
            return deja

        # 2-3. Version d'une fiche au même chemin, ou nouvelle fiche.
        deja, doc, version_archivee, ancien_resume = await self._fiche_a_traiter(
            file_path, source, db, hash_sha256, chemin_absolu, nom_fichier, mtime_fichier)
        if deja is not None:
            return deja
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
        là (fichier infecté ou nul : l'appelant renvoie l'id sans flush final ni journal de fin)."""
        if await self._antivirus_ou_nul(doc, doc_id, file_path, db):
            return True
        texte = await self._extraire_tika(doc, file_path, db)
        # Profil du partage (plan partages, étape 7) : « sans IA » ou « catalogue » → Tika seul (texte
        # et étiquettes), ni transcription, ni enrichissement, ni vecteurs. Seul le chemin automatique
        # (`differer_ia`) le lit : un scan finalisé à la main garde son IA immédiate.
        ia_permise = not differer_ia or await self._ia_permise(db, chemin_absolu)
        texte = await self._transcrire_audio(doc, doc_id, file_path, texte, ia_permise, db)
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
        from services import job_handlers   # import local : job_handlers dépend du worker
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

    async def _update_version(
        self,
        doc: Document,
        nouveau_hash: str,
        file_path: Path,
        db: AsyncSession,
        *,
        mtime_fichier: datetime | None = None,
    ) -> tuple["Document", "Version"]:
        """
        Archive la version actuelle d'un document et prépare la mise à jour.
        Supprime les embeddings et métadonnées IA obsolètes.
        Retourne (document mis à jour, objet Version archivé).
        """
        # Déterminer le prochain numéro de version
        result = await db.execute(
            select(func.count()).select_from(Version).where(Version.document_id == doc.id)
        )
        nb_versions = result.scalar_one() or 0
        numero_version = nb_versions + 1

        # Créer l'entrée Version (archive l'état actuel avant mise à jour). Le libellé est la
        # `version` de l'en-tête Markdown de l'ANCIEN contenu (ex. « 1.5.17 »), s'il y en avait un.
        en_tete = (doc.tika_metadata or {}).get("front_matter") or {}
        version = Version(
            document_id=doc.id,
            numero_version=numero_version,
            hash_sha256=doc.hash_sha256,
            taille_octets=doc.taille_octets,
            libelle=en_tete.get("version") if isinstance(en_tete, dict) else None,
        )
        db.add(version)
        # Garder le TEXTE de la version remplacée (relisible depuis l'historique), 5 au plus.
        version.chemin_archive = await asyncio.to_thread(
            _archiver_texte, str(doc.id), numero_version, doc.texte_extrait)
        await db.flush()
        await _purger_archives(db, doc.id)

        # Supprimer embeddings et métadonnées obsolètes (seront régénérés) — SAUF les corrections faites
        # à la main (B7) : la fiche est reposée réduite à elles, l'IA remplira le reste.
        ancienne_meta = (await db.execute(
            select(MetadonneeIA).where(MetadonneeIA.document_id == doc.id))).scalar_one_or_none()
        garde = corrections.instantane(ancienne_meta)
        await db.execute(delete(Embedding).where(Embedding.document_id == doc.id))
        await db.execute(delete(MetadonneeIA).where(MetadonneeIA.document_id == doc.id))
        if ancienne_meta is not None:
            db.expunge(ancienne_meta)   # supprimée en SQL : la session ne doit plus la suivre
        if garde is not None:
            db.add(corrections.reposer(doc.id, garde))
        # Faits lus par l'IA en mode Question (B6) : périmés avec l'ancien contenu (l'empreinte du
        # texte suffirait à les écarter, on ne garde simplement pas de lignes mortes).
        await db.execute(delete(FaitDocument).where(FaitDocument.document_id == doc.id))

        # Mettre à jour le document avec le nouveau hash
        stat = file_path.stat()
        doc.hash_sha256 = nouveau_hash
        doc.taille_octets = stat.st_size
        doc.date_modification_fichier = mtime_fichier or datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
        doc.statut = "pending"
        doc.erreur = None

        await db.flush()
        log.info("Version archivée", doc_id=str(doc.id), numero_version=numero_version)
        return doc, version

    @avec_usage("enrichissement")
    async def _generate_diff_resume(
        self,
        version: "Version",
        ancien_resume: str | None,
        nouveau_texte: str,
        db: AsyncSession,
    ) -> None:
        """
        Génère via Ollama un résumé des changements entre l'ancienne et la nouvelle version.
        Met à jour Version.diff_resume.
        """
        ancien = ancien_resume or "Aucun résumé disponible pour la version précédente."
        nouveau_texte_tronque = nouveau_texte[:8000]

        prompt = prompts.rendre_cadre("version.diff_resume", ancien=ancien,   # registre (prompts A3c)
                                extrait=nouveau_texte_tronque)

        try:
            from services import runtime_config
            diff = await self.ollama.generate(prompt, model=runtime_config.model_for("enrichissement"))
            version.diff_resume = diff.strip()
            await db.flush()
            log.info("Diff résumé généré", version_id=str(version.id), diff=diff[:80])
        except Exception as e:
            log.warning("Génération diff résumé échouée", version_id=str(version.id), erreur=str(e))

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
                    data, modele, reponse_ok = candidat_data, cand, True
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

    async def process_zip(self, zip_path: Path, source: str = "upload", db: AsyncSession = None,
                          folder_tag: str | None = None, differer_ia: bool = True) -> list[str]:
        """
        Traite un fichier ZIP via Tika /rmeta qui retourne un document par fichier.
        Chaque sous-document est inséré comme document indépendant.

        Returns:
            Liste des IDs de documents créés
        """
        log.info("Traitement ZIP", fichier=zip_path.name)

        # Antivirus AVANT Tika, comme `process_file` et `ia_contenu`. Plus strict qu'eux : une archive
        # est un conteneur (un seul fichier piégé suffit) et aucune fiche n'existe pour porter un
        # statut `error` — un verdict infecté OU « non examiné » refuse l'archive, rien n'est indexé.
        # Antivirus éteint dans la configuration (`desactive`) : choix de l'administrateur, accepté.
        clean, signature, etat_av = await clamav_service.scan_file(str(zip_path))
        if not clean:
            log.warning("ZIP INFECTÉ — refusé", fichier=zip_path.name, signature=signature)
            raise ArchiveRefusee(f"Menace détectée par l'antivirus : {signature}", infecte=True)
        if etat_av == clamav_service.NON_SCANNE:
            log.warning("ZIP non examiné par l'antivirus — refusé", fichier=zip_path.name)
            raise ArchiveRefusee("Archive non examinée par l'antivirus (trop grosse ou antivirus injoignable) : "
                                 "refusée, rien n'est indexé")
        if etat_av == clamav_service.DESACTIVE:
            log.warning("Antivirus désactivé par la configuration : archive ZIP non examinée", fichier=zip_path.name)

        # Tika /rmeta retourne une liste : un dict par fichier dans le ZIP
        metadata_list = await self.tika.extract_metadata(zip_path)
        log.info("ZIP extrait par Tika", nb_fichiers=len(metadata_list))

        doc_ids = []
        for i, metadata in enumerate(metadata_list):
            texte = _contenu_tika(metadata)
            nom_fichier = (
                metadata.get("resourceName")
                or metadata.get("dc:title")
                or f"{zip_path.stem}_fichier_{i + 1}"
            )
            type_mime = (metadata.get("Content-Type") or "").split(";")[0].strip()
            extension = Path(nom_fichier).suffix.lstrip(".").lower() if "." in nom_fichier else "bin"

            # Pas de hash SHA256 fiable pour les sous-fichiers sans les extraire physiquement
            # On hash le contenu texte pour la déduplication
            import hashlib
            hash_contenu = hashlib.sha256(texte.encode("utf-8", errors="replace")).hexdigest()

            result = await db.execute(select(Document.id).where(Document.hash_sha256 == hash_contenu).limit(1))
            if result.first():
                log.info("Sous-document ZIP déjà indexé", nom=nom_fichier)
                continue

            doc = Document(
                chemin=f"{zip_path.resolve()}::{nom_fichier}",
                nom=nom_fichier,
                extension=extension,
                type_mime=type_mime or None,
                hash_sha256=hash_contenu,
                taille_octets=len(texte.encode("utf-8")),
                texte_extrait=texte,
                tika_metadata=metadata,
                statut="extracted",
                source=source,
                date_derniere_extraction=datetime.now(tz=timezone.utc),
            )
            db.add(doc)
            await db.flush()
            doc_id = str(doc.id)

            try:
                if texte.strip() and differer_ia:
                    doc.statut = "extracted"   # l'IA suit, par étapes (jobs `ia_enrich` puis `ia_embed`)
                    await self._mettre_ia_en_file(
                        db, doc_id, {"document_id": doc_id, "embed": True, "cible": nom_fichier})
                elif texte.strip():
                    # `enriched` seulement si l'IA a produit des métadonnées (comme le pipeline
                    # principal) ; sinon `extracted` (re-enrichissable, non trompeur). Avant, on
                    # marquait `enriched` inconditionnellement → des docs `enriched` sans
                    # `metadonnees_ia`.
                    await self._ia_immediate(doc, texte, db, doc_id, None, None, cible=nom_fichier)
                else:
                    doc.statut = "extracted"
            except Exception as e:
                doc.statut = "error"
                doc.erreur = str(e)
                log.error("Erreur sous-document ZIP", nom=nom_fichier, erreur=str(e))

            await db.flush()
            doc_ids.append(doc_id)

        log.info("Traitement ZIP terminé", nb_documents=len(doc_ids))
        return doc_ids
