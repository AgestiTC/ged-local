"""
Service Transcription audio — parole → texte (local)
====================================================
Transcrit les fichiers audio (dictaphone Plaud/openplaud, mémos, réunions…) pour
les rendre **indexables et recherchables** dans la GED, au même titre qu'un document
texte. 100 % local : appelle un **serveur de transcription auto-hébergé** exposant
l'API **compatible OpenAI** `POST /v1/audio/transcriptions` — standard couvrant
faster-whisper-server / Speaches, LocalAI, whisper.cpp (mode server), vLLM…

Configuration (Paramètres → Transcription audio, surchargeable en base) :
  - `transcription_url`     : URL de base du serveur (ex. `http://localhost:8001`) ; vide = désactivé ;
  - `transcription_model`   : modèle (ex. `Systran/faster-whisper-large-v3`, `whisper-1`) ;
  - `transcription_langue`  : langue attendue (ex. `fr`) — indice, améliore la précision ;
  - `transcription_api_key` : clé d'API éventuelle (chiffrée) — souvent inutile en local.

Les enregistrements longs sont découpés (`PART_S`) : une réunion de 81 min dépassait le délai de lecture
de 30 min, recommençait, et n'aboutissait jamais (13/12/2026).

IA GECO : `transcribe(…, garde_geco=…)` envoie chaque part à l'AIGUILLEUR au lieu du serveur local. Réservé
à une demande faite à l'écran (`services.plaud.taches`) ; sans garde, rien ne sort.

Relais : une transcription locale dont la tâche l'autorise (`geco_secours`) attend chaque part `PATIENCE_S` au plus,
puis GECO fait la suite. Si GECO échoue à son tour, on revient au local, sans limite cette fois.
"""
from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path

import httpx

from logger import get_logger
from services import crypto, geco_secours, http_partage, runtime_config, verrou_partage
from utils import son as decoupe
from utils.boucles import en_boucle
from utils.erreurs import motif

log = get_logger(__name__)

# Extensions audio prises en charge (parole). Les vidéos ne sont pas transcrites ici.
AUDIO_EXTENSIONS = {
    "mp3", "wav", "flac", "aac", "ogg", "wma", "m4a", "opus", "aiff", "alac", "amr", "3ga",
}

# Timeout généreux : une longue dictée peut être lente à transcrire (facteur temps réel).
_TIMEOUT = httpx.Timeout(connect=10.0, read=1800.0, write=60.0, pool=10.0)

# Délai de la SONDE d'état, volontairement court : elle alimente les voyants de l'en-tête. Voxtral
# arrêté sur PC-GAME (pare-feu qui jette les paquets) la faisait durer 30 s, et tous les voyants
# passaient au rouge — Ollama compris, alors que l'IA répondait (09/10/2026).
_TIMEOUT_SONDE = httpx.Timeout(connect=2.0, read=3.0, write=3.0, pool=3.0)


# Durée d'une part : bien sous le délai de lecture, et sous les 32 Mio acceptés par l'AIGUILLEUR.
PART_S = 600
# GECO : son serveur coupe une requête trop longue (504 après ~90 s sur une part de 10 min, 21/12/2026) ; des parts courtes.
PART_GECO_S = 120
# Part en boucle, ou coupée par GECO : reprise par morceaux courts. Le modèle s'emballe surtout sur les longs, et une
# minute perdue vaut mieux qu'une réunion entière.
PART_REPRISE_S = 60
PASSAGE_PERDU = "[Passage non transcrit : l'IA n'a pas réussi à le lire.]"
# IA GECO arrêtée en route (saturée, en panne) après des parties lues : la fin manque, ce qui a été lu est gardé.
PASSAGE_INTERROMPU = "[Passage non transcrit : IA GECO s'est arrêtée ici. Refaites la transcription plus tard pour compléter.]"
# 429 de GECO (trop d'envois, 22/12/2026 : 46 envois en 30 min, puis refus, tout perdu) : attendre puis renvoyer.
ATTENTES_429 = (30.0, 60.0, 120.0)
ATTENTE_429_MAX = 300.0
PART_MAX_OCTETS = 31 * 1024 * 1024
# Attente d'une part locale (place comprise) avant le relais GECO. Carte pleine, Voxtral a mis 284 s pour UNE seconde de
# son, et dépassé 30 min sur une part de 10 min (21/12/2026).
PATIENCE_S = 300.0


class TranscriptionError(RuntimeError):
    pass


class ServeurIndisponible(TranscriptionError):
    """Le serveur ne répond pas, est occupé ou en panne : un autre peut faire le travail (≠ son refusé)."""


class TropDeRequetes(TranscriptionError):
    """429 : le serveur limite les envois. `attente` = ce que dit son Retry-After, s'il le dit."""

    def __init__(self, message: str, attente: float | None = None):
        super().__init__(message)
        self.attente = attente


class GecoSaturee(ServeurIndisponible):
    """GECO refuse encore les envois (429) après les attentes prévues."""


class PartieCoupee(TranscriptionError):
    """GECO a coupé la requête (504) : souvent un modèle emballé qui ne s'arrête plus. Plus court, le son peut passer."""


class TranscriptionEnBoucle(TranscriptionError):
    """Plus de la moitié du son est illisible (modèle emballé, ou requêtes coupées) : texte refusé. Un nouvel essai
    aussitôt n'y changerait rien."""

    def __init__(self, partie: int, parties: int):
        ou = f" (partie {partie} sur {parties})" if parties > 1 else ""
        super().__init__(f"Transcription en boucle ou interrompue sur plus de la moitié du son{ou}. Ce texte n'est pas "
                         "gardé. Réécoutez le son, puis relancez plus tard ou avec une autre IA.")


def _nom_part(p: Path, ext: str, part: bytes) -> str:
    """
    Nom propre au CONTENU du morceau. Le proxy Voxtral reconnaît un envoi à (nom, taille, modèle) pendant une
    heure : sous un même nom, deux morceaux de même taille recevaient le même texte. L'empreinte, plutôt qu'un
    identifiant au hasard, laisse un second essai du même morceau retrouver le résultat déjà calculé.
    """
    return f"{p.stem}-{hashlib.sha256(part).hexdigest()[:16]}.{ext}"


Progres = Callable[[int, int], Awaitable[None]]       # (part commencée, nombre de parts)
GardeGeco = Callable[[], Awaitable[str | None]]       # motif de refus, ou None : relu avant CHAQUE envoi


# Une transcription à la fois AU TOTAL (tous processus : verrou en base, `verrou_partage`, étape 12) :
# elle charge la même carte graphique que l'IA, et `indexation` (classe io, 3 places) pourrait sinon en
# lancer trois ensemble, hors budget GPU. Même patron que `tika_service._verrou_tika` (un sémaphore par
# boucle d'événements pour la part locale).
_verrous: dict[int, asyncio.Semaphore] = {}


# Attente maximale d'une place de transcription (secondes) : au-delà, `VerrouIndisponible`.
ATTENTE_MAX_S = 3600


def _verrou_transcription() -> AbstractAsyncContextManager[None]:
    """Contexte d'une transcription : l'unique place partagée (tous processus) + le sémaphore local."""
    return verrou_partage.verrou("transcription", 1, attente_max_s=ATTENTE_MAX_S, local=_verrou_local())


def _verrou_local() -> asyncio.Semaphore:
    boucle = id(asyncio.get_running_loop())
    if boucle not in _verrous:
        _verrous.clear()                       # boucle précédente terminée : son verrou ne sert plus
        _verrous[boucle] = asyncio.Semaphore(1)
    return _verrous[boucle]


def _base_url() -> str:
    """URL de base du serveur de transcription (sans slash final), ou '' si non configurée."""
    return (runtime_config.effective("transcription_url") or "").strip().rstrip("/")


def is_enabled() -> bool:
    """La transcription est active dès qu'une URL de serveur est configurée."""
    return bool(_base_url())


def _api_key() -> str:
    brut = runtime_config.effective("transcription_api_key") or ""
    return crypto.decrypt(brut).strip() if brut else ""


def _headers() -> dict:
    key = _api_key()
    return {"Authorization": f"Bearer {key}"} if key else {}


def _content_type(ext: str) -> str:
    return {
        "mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac", "ogg": "audio/ogg",
        "m4a": "audio/mp4", "aac": "audio/aac", "opus": "audio/opus", "wma": "audio/x-ms-wma",
    }.get(ext, "application/octet-stream")


def _extraire_texte(payload: object) -> str:
    """Extrait le texte d'une réponse (JSON `{text}` / segments, ou texte brut)."""
    if isinstance(payload, str):
        return payload.strip()
    if isinstance(payload, dict):
        if isinstance(payload.get("text"), str):
            return payload["text"].strip()
        segs = payload.get("segments")
        if isinstance(segs, list):
            return " ".join(s.get("text", "").strip() for s in segs if isinstance(s, dict)).strip()
    return ""


async def _envoyer(client: httpx.AsyncClient, url: str, nom: str, son: bytes, data: dict) -> str:
    r = await client.post(url, data=data, files={"file": (nom, son, _content_type(nom.rsplit(".", 1)[-1]))})
    if r.status_code == 429:
        try:
            attente: float | None = float(r.headers.get("retry-after", ""))
        except ValueError:
            attente = None
        raise TropDeRequetes(f"Transcription HTTP 429 : {r.text[:200]}", attente)
    if r.status_code >= 400:
        erreur = ServeurIndisponible if r.status_code >= 500 else TranscriptionError
        raise erreur(f"Transcription HTTP {r.status_code} : {r.text[:200]}")
    try:
        payload = r.json()
    except ValueError:
        payload = r.text
    return _extraire_texte(payload)


async def _part_locale(nom: str, son: bytes, data: dict) -> str:
    try:
        async with _verrou_transcription():
            async with http_partage.vue("transcription", timeout=_TIMEOUT, headers=_headers()) as client:
                return await _envoyer(client, f"{_base_url()}/v1/audio/transcriptions", nom, son, data)
    except verrou_partage.VerrouIndisponible as exc:
        raise ServeurIndisponible(f"Transcription occupée : {exc}") from exc
    except httpx.HTTPError as exc:
        raise ServeurIndisponible(f"Serveur de transcription injoignable : {motif(exc)}") from exc


async def _part_geco(nom: str, son: bytes, data: dict, garde: GardeGeco) -> str:
    """Une part vers GECO ; refusée pour trop d'envois (429), elle repart après une attente, puis `GecoSaturee`."""
    for attente in (*ATTENTES_429, None):
        try:
            return await _envoi_geco(nom, son, data, garde)
        except TropDeRequetes as exc:
            if attente is None:
                raise GecoSaturee("IA GECO limite les envois (HTTP 429, trop de requêtes) : la suite n'a pas pu "
                                  "partir. Relancez plus tard.") from exc
            pause = min(exc.attente if exc.attente is not None else attente, ATTENTE_429_MAX)
            log.warning("IA GECO limite les envois (429) — nouvel envoi après une pause", pause_s=pause)
            await asyncio.sleep(pause)
    raise AssertionError("inatteignable")


async def _envoi_geco(nom: str, son: bytes, data: dict, garde: GardeGeco) -> str:
    """Un envoi vers GECO, par l'AIGUILLEUR. Le doute refuse : garde relue, puis trace écrite, AVANT l'envoi."""
    from services import audit
    from services.ollama_contexte import entetes_projet
    if refus := await garde():
        raise TranscriptionError(refus)
    if len(son) > PART_MAX_OCTETS:
        raise TranscriptionError("Enregistrement trop gros pour IA GECO : repasse sur IA LOCAL et relance.")
    try:
        await audit.emit_strict("sortie_geco", "info", acteur="worker", cible="transcription",
                                message=f"Envoi vers GECO (transcription) : {len(son)} octet(s) de son",
                                detail={"usage": "transcription", "modele": data["model"], "nb_octets": len(son)})
    except Exception as exc:  # noqa: BLE001 — pas de trace, pas d'envoi
        raise TranscriptionError("Le journal d'activité est indisponible : rien n'est envoyé à IA GECO.") from exc
    base = (runtime_config.effective("ollama_url") or "").strip().rstrip("/")
    try:
        async with http_partage.vue("transcription_geco", timeout=_TIMEOUT,
                                    headers={**entetes_projet(), "X-AI-Usage": "transcription"}) as client:
            return await _envoyer(client, f"{base}/v1/audio/transcriptions", nom, son, data)
    except httpx.HTTPError as exc:
        raise TranscriptionError(f"IA GECO injoignable : {motif(exc)}") from exc
    except TranscriptionError as exc:
        if isinstance(exc, ServeurIndisponible) and "HTTP 504" in str(exc):
            raise PartieCoupee("IA GECO n'a pas rendu une partie du son à temps (504).") from exc
        if "projet_non_autorise" in str(exc) or "n'est pas autoris" in str(exc):
            raise TranscriptionError("L'AIGUILLEUR n'autorise pas encore Matothèque à transcrire avec IA GECO "
                                     "(réglage « projets_transcription_geco » : y ajouter ged-local).") from exc
        raise


async def _lisible(morceau: bytes, envoyer: Callable[[bytes], Awaitable[str]]) -> str | None:
    """Le texte d'un morceau, ou None s'il est en boucle ou coupé par GECO. Toute autre panne remonte."""
    try:
        rendu = await envoyer(morceau)
    except PartieCoupee:
        return None
    return None if en_boucle(rendu) else rendu


async def _reprendre(part: bytes, envoyer: Callable[[bytes], Awaitable[str]]) -> tuple[list[str], bool]:
    """Une part illisible, refaite par morceaux courts : (textes, abandonnée ?). Un morceau qui résiste devient
    `PASSAGE_PERDU`. Abandonnée si elle ne se coupe pas, ou dès que plus de la moitié des morceaux est perdue ; ce qui
    a été lu avant est gardé."""
    morceaux = await asyncio.to_thread(decoupe.decouper, part, PART_REPRISE_S)
    if len(morceaux) < 2:
        return [PASSAGE_PERDU], True
    textes: list[str] = []
    perdus = 0
    for m in morceaux:
        rendu = await _lisible(m, envoyer)
        textes.append(PASSAGE_PERDU if rendu is None else rendu)
        perdus += rendu is None
        if perdus * 2 > len(morceaux):
            return textes, True
    return textes, False


def _assembler(textes: list[str]) -> str:
    """Les textes à la suite, sans les vides ; des passages perdus qui se suivent n'en font qu'un."""
    gardes: list[str] = []
    for t in textes:
        if t and not (t == PASSAGE_PERDU and gardes and gardes[-1] == PASSAGE_PERDU):
            gardes.append(t)
    return "\n\n".join(gardes)


def a_trous(texte: str | None) -> bool:
    """Des passages manquent-ils dans cette transcription ? (Début de la mention : sa fin a changé le 21/12/2026.)"""
    return "[Passage non transcrit" in (texte or "")


def _reglages(modele: str) -> dict:
    data = {"model": runtime_config.effective(modele).strip(), "response_format": "json"}
    if langue := (runtime_config.effective("transcription_langue") or "").strip():
        data["language"] = langue
    return data


class _Relais:
    """Une transcription locale qui peut finir chez GECO. `garde` posée = GECO fait la suite ; `ferme` = plus de relais."""

    def __init__(self, p: Path, ext: str, au_passage: Callable[[], Awaitable[None]]):
        self._p, self._ext, self._au_passage = p, ext, au_passage
        self._garde: GardeGeco | None = None
        self._ferme = self._rendu = False

    async def part(self, son: bytes, data: dict) -> str:
        nom = _nom_part(self._p, self._ext, son)
        if self._garde is None and not self._ferme:
            garde = await geco_secours.garde_transcription()
            if garde is None:
                return await _part_locale(nom, son, data)
            try:
                return await asyncio.wait_for(_part_locale(nom, son, data), PATIENCE_S)
            except TimeoutError:
                motif_relais = "carte_saturee"
            except ServeurIndisponible:
                motif_relais = "pc_game_injoignable"
            self._garde = garde
            await geco_secours.noter_transcription(motif_relais)
            await self._au_passage()
        if self._garde is not None:
            try:
                return await self._chez_geco(son, self._garde)
            except TranscriptionError as exc:
                log.warning("Relais IA GECO en échec — la transcription revient en local", erreur=str(exc)[:200])
                self._garde, self._ferme = None, True
                if not self._rendu:
                    geco_secours.annuler_transcription()
                await self._au_passage()
        return await _part_locale(nom, son, data)

    async def _chez_geco(self, son: bytes, garde: GardeGeco) -> str:
        data, textes = _reglages("transcription_geco_modele"), []
        for m in await asyncio.to_thread(decoupe.decouper, son, PART_GECO_S) or [son]:
            textes.append(await _part_geco(_nom_part(self._p, self._ext, m), m, data, garde))
        self._rendu = True
        return "\n\n".join(t for t in textes if t)


async def transcribe(file_path: str | Path, *, garde_geco: GardeGeco | None = None, progres: Progres | None = None) -> str:
    """
    Transcrit un fichier audio en texte. Serveur local, sauf si `garde_geco` est donnée (IA GECO). Lève
    `TranscriptionError` si le service est indisponible ou répond en erreur (l'appelant retombe alors sur le
    catalogage média sans texte), `TranscriptionEnBoucle` si plus de la moitié des parts reste illisible
    même reprise par morceaux courts : contrôlé après CHAQUE part, pour ne pas occuper la carte pour rien. En deçà,
    le texte est rendu avec ses trous (`PASSAGE_PERDU`).
    """
    if garde_geco is None and not _base_url():
        raise TranscriptionError("Transcription non configurée (URL manquante)")

    p = Path(file_path)
    data = _reglages("transcription_model" if garde_geco is None else "transcription_geco_modele")

    son = await asyncio.to_thread(p.read_bytes)
    parts = await asyncio.to_thread(decoupe.decouper, son, PART_S if garde_geco is None else PART_GECO_S)
    if len(parts) < 2:
        parts = [son]   # court, ou format qu'on ne sait pas couper : le fichier tel quel
    vrai = decoupe.genre(son)
    ext = vrai if vrai == "ogg" else p.suffix.lstrip(".")   # un « .mp3 » de Plaud est souvent de l'Ogg

    textes: list[list[str]] = []   # par part
    abandonnees = 0

    async def avancer() -> None:
        if progres is not None:
            await progres(len(textes), len(parts))

    relais = _Relais(p, ext, avancer)

    async def envoyer(morceau: bytes) -> str:
        if garde_geco is not None:
            return await _part_geco(_nom_part(p, ext, morceau), morceau, data, garde_geco)
        return await relais.part(morceau, data)

    for i, part in enumerate(parts):
        await avancer()
        try:
            rendu = await _lisible(part, envoyer)
            if rendu is None:
                morceaux, abandonnee = await _reprendre(part, envoyer)
        except ServeurIndisponible:
            # IA GECO arrêtée en route (saturée, en panne) : ce qui a été lu est gardé, la fin est un trou signalé ;
            # sans rien de lu, ou avec plus de la moitié qui manque, l'erreur remonte.
            if garde_geco is None or (abandonnees + len(parts) - i) * 2 > len(parts):
                raise
            log.warning("IA GECO arrêtée en route — le texte déjà lu est gardé", partie=i + 1, parties=len(parts))
            textes.append([PASSAGE_INTERROMPU])
            break
        if rendu is not None:
            textes.append([rendu])
            continue
        log.warning("Part illisible (boucle ou coupure) — reprise par morceaux courts", modele=data["model"],
                    partie=i + 1, parties=len(parts), abandonnee=abandonnee, perdus=morceaux.count(PASSAGE_PERDU))
        abandonnees += abandonnee
        if abandonnees * 2 > len(parts):
            raise TranscriptionEnBoucle(i + 1, len(parts))
        textes.append(morceaux)
    texte = _assembler([t for part in textes for t in part])
    log.info("Transcription audio", fichier=p.name, modele=data["model"], nb_chars=len(texte), parts=len(parts),
             relais_geco=geco_secours.utilise())
    return texte


async def check_health() -> bool:
    """Teste la joignabilité du serveur (liste des modèles ou racine). Non bloquant."""
    base = _base_url()
    if not base:
        return False
    # Proxy Voxtral de PC-GAME : `/voxtral/state` dit, en quelques millisecondes, si Voxtral LUI-MÊME
    # répond (en veille compris : il se réveille à la transcription suivante). À privilégier sur
    # `/v1/models`, que ce proxy fusionne avec la liste d'Ollama : une passerelle Ollama injoignable
    # y fait attendre 30 s et passait la pastille au rouge alors que la transcription n'en dépend pas
    # (20/11/2026). Un autre serveur (faster-whisper, Speaches…) répond 404 ici : on retombe sur les
    # chemins génériques.
    try:
        async with http_partage.vue("transcription", timeout=_TIMEOUT_SONDE, headers=_headers()) as client:
            r = await client.get(f"{base}/voxtral/state")
        if r.status_code == 200:
            try:
                return r.json().get("sleeping") is not None   # None = vLLM injoignable derrière le proxy
            except ValueError:
                pass
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return False   # serveur injoignable : inutile d'essayer les autres chemins
    except httpx.HTTPError:
        pass
    for chemin in ("/v1/models", "/health", "/"):
        try:
            async with http_partage.vue("transcription", timeout=_TIMEOUT_SONDE, headers=_headers()) as client:
                r = await client.get(f"{base}{chemin}")
            if r.status_code < 500:
                return True
        except (httpx.ConnectError, httpx.ConnectTimeout):
            # Serveur injoignable : les autres chemins échoueraient pareil. Les essayer quand
            # même coûtait 3 × 10 s — plus que le délai du navigateur (voir `_TIMEOUT_SONDE`).
            return False
        except httpx.HTTPError:
            continue
    return False
