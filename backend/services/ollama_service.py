"""
Service Ollama — Client LLM et Embeddings
==========================================
Client async pour Ollama (modèles locaux).

Endpoints utilisés :
  POST /api/generate    → génération de texte (streaming ou non)
  POST /api/embeddings  → calcul de vecteurs d'embedding
  GET  /api/tags        → liste des modèles disponibles

Attention :
  - Mixtral (26 GB) est lent → timeout long configuré
  - Ne pas lancer d'embeddings pendant une génération (RAM)
  - La file d'attente (table jobs) gère l'exclusion mutuelle
"""

import asyncio
import codecs
import json
import re
from collections.abc import AsyncGenerator, Iterator
from contextlib import aclosing, contextmanager
from contextvars import ContextVar

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from database import AsyncSessionLocal
from logger import get_logger
from services import carte_occupee, geco_secours, http_partage, ia_echecs, intentions, runtime_config
from services.ollama_contexte import (  # noqa: F401 — ré-exportés : importés depuis `ollama_service` partout
    _PRIORITE_IA,
    _USAGE_DEFAUT,
    _USAGE_IA,
    avec_usage,
    entetes_projet,
    priorite_ia,
    usage_ia,
)
from services.ollama_embeddings import EmbeddingsMixin
from services.ollama_erreurs import (  # noqa: F401
    CODE_PROJET_NON_AUTORISE,
    CODE_SORTIE_NON_DEMANDEE,
    CODE_SURFACE_NON_PERMISE,
    PREFIXE_GECO,
    EmbedLotNonSupporte,
    ErreurGeco,
    _attente_deja_longue,
    _code_refus,
    _decision,
    _rejouable,
    _rejouable_par_paquet,
    erreur_http_geco,
    est_geco,
)
from services.ollama_modeles import ModelesMixin

log = get_logger(__name__)

# Un modèle déjà résident répond avec un `load_duration` de quelques millisecondes ; un vrai
# chargement du llama3.1 (4,9 Go) prend plusieurs secondes. 2 s sépare nettement les deux.
_SEUIL_RECHARGEMENT_S = 2.0














PLAFOND_GECO_OCTETS = 32 * 1024 * 1024   # plafond de l'AIGUILLEUR par requête
PLAFOND_LECTURE_OCTETS = 8 * 1024 * 1024   # réponse GECO : au-delà, on coupe (texte seulement)
# Usages DÉCLARÉS (`usage_ia`) refusés en plus de la liste blanche (ceinture et bretelles).
USAGES_DE_FOND = frozenset({"enrichissement", "embeddings", "vision"})




# Marque « envoi GECO autorisé » : ContextVar, défaut None = REFUS. Posée UNIQUEMENT par le
# gestionnaire de contexte ci-dessous, appelé par une route interactive (après la résolution du modèle)
# ou par le worker (après le recontrôle d'un job interactif marqué). Sa valeur nomme l'origine de
# l'envoi (route ou type de job) pour le journal.
_SORTIE_GECO: ContextVar[str | None] = ContextVar("sortie_geco_autorisee", default=None)


@contextmanager
def sortie_geco_autorisee(origine: str) -> Iterator[None]:
    """
    Ouvre, le temps du bloc, l'autorisation d'envoyer vers GECO. `origine` : route (« /api/… ») ou
    « job:<type> ». Une tâche créée dans le bloc en hérite (copie du contexte) ; un générateur en flux
    doit l'ouvrir DANS son corps (il s'exécute hors du contexte de la route).
    """
    jeton = _SORTIE_GECO.set(origine)
    try:
        yield
    finally:
        try:
            _SORTIE_GECO.reset(jeton)
        except ValueError:   # reprise d'un générateur dans un autre contexte : on referme quand même
            _SORTIE_GECO.set(None)


async def destination_en_base() -> str | None:
    """
    `ia_destination` lu DIRECTEMENT EN BASE (session fraîche), jamais dans le cache du processus : un
    cache périmé (un autre processus vient de repasser sur LOCAL) ne doit pas laisser partir une requête.
    Rend la valeur normalisée, ou None si la ligne est absente ou la lecture impossible (= refus).
    Bascule AUTOMATIQUE (PC-GAME arrêté, `services/bascule_geco.py`) : vaut « geco » elle aussi, relue
    de la même façon (interrupteur + horodatage de la bascule, en base).
    """
    try:
        from sqlalchemy import select

        from models.config import Config
        from services import bascule_geco
        cles = ("ia_destination", bascule_geco.CLE_ACTIVE, bascule_geco.CLE_DEPUIS)
        async with AsyncSessionLocal() as db:
            lignes = {cle: valeur for cle, valeur in (await db.execute(
                select(Config.cle, Config.valeur).where(Config.cle.in_(cles)))).all()}
        valeur = (lignes.get("ia_destination") or "").strip().lower()
        if valeur != "geco" and bascule_geco.en_cours_d_apres(lignes):
            return "geco"
        return valeur or None
    except Exception as e:  # noqa: BLE001 — jamais « ouvert » sur une erreur de lecture
        log.error("Lecture de ia_destination impossible — envoi GECO refusé", erreur=type(e).__name__)
        return None


async def authentification_en_base() -> bool:
    """
    L'authentification est-elle ACTIVE et NON SUSPENDUE, lue DIRECTEMENT EN BASE (comme
    `destination_en_base`) ? L'IA GECO est réservée à une session administrateur : sans contrôle
    d'accès en vigueur, « administrateur » ne veut plus rien dire. Pendant une suspension de secours
    toute personne qui joint l'API a tous les droits ; authentification éteinte, de même. Dans les deux
    cas rien ne sort — y compris une tâche mise en file AVANT par un administrateur.
    Lecture impossible = False (refus).
    """
    try:
        from sqlalchemy import select

        from models.config import Config
        from services.acces import CLE_SUSPENSION, lire_echeance
        from services.oidc_service import valeur_active
        async with AsyncSessionLocal() as db:
            lignes = {cle: valeur for cle, valeur in (await db.execute(
                select(Config.cle, Config.valeur).where(Config.cle.in_(("auth_active", CLE_SUSPENSION))))).all()}
        return valeur_active(lignes.get("auth_active")) and lire_echeance(lignes.get(CLE_SUSPENSION)) is None
    except Exception as e:  # noqa: BLE001 — jamais « ouvert » sur une erreur de lecture
        log.error("Lecture de l'état de l'authentification impossible — envoi GECO refusé", erreur=type(e).__name__)
        return False

















class OllamaService(EmbeddingsMixin, ModelesMixin):
    """Client async pour Ollama."""

    def __init__(self, base_url: str | None = None):
        # URL effective : surcharge base (runtime_config) > variable d'env.
        self.base_url = base_url or runtime_config.effective("ollama_url")
        self.timeout = runtime_config.delai_ollama_s()

    @staticmethod
    def _keep_alive_for(model: str | None) -> str | int:
        """
        `keep_alive` à envoyer pour un modèle donné. Le modèle ÉPINGLÉ partagé (llama3.1) reste
        résident en permanence (`-1`) ; les autres gardent le défaut.

        Pourquoi : `keep_alive` d'Ollama est un attribut du **chargement en cours**, réécrit à CHAQUE
        requête (le dernier appelant gagne). En envoyant 30 min sur llama3.1, Matothèque écrasait le
        verrou `-1` posé par JARVIS (Home Assistant) sur le GPU partagé → JARVIS repayait le chargement
        (mesuré, note VRAM PC-GAME 04/09/2026). On aligne donc llama3.1 sur `-1`.

        🔴 **L'entier, pas la chaîne.** Ollama attend une durée Go (« 30m », « -1s ») **ou un nombre
        de secondes**. `"-1"` n'est ni l'un ni l'autre : il est refusé en **HTTP 400**
        (`time: missing unit in duration "-1"`), en 1 ms. Mesuré par la capture E0 d'AIGUILLEUR sur
        la PRODUCTION le 05/09/2026 : **488 refus en 7 h 30, 9,5 % du trafic de la carte**. Personne
        ne le voyait — le refus est instantané, le repli « même famille » prenait le relais, et
        l'utilisateur obtenait sa classification. Sauf que l'enrichissement ne tournait JAMAIS sur
        llama3.1, et que la chaîne de repli finissait par charger un modèle de 41 Gio qui débordait
        en RAM et faisait évincer par Ollama… le llama3.1 épinglé que ce code protège. Le correctif
        censé aider JARVIS lui coûtait ses 61 s de latence vocale.
        """
        pinned = runtime_config.modele_epingle()
        if model and pinned and model.split(":")[0].lower() == pinned.split(":")[0].lower():
            return -1

        # Même garde sur la valeur d'environnement : `OLLAMA_KEEP_ALIVE=-1` dans un `.env`
        # rejouerait le même 400 par le même chemin. `-1`, `"-1s"` et `"-1"` se ressemblent
        # à l'œil et ne font pas du tout la même chose — on retire donc le piège plutôt que
        # de compter sur la vigilance (suggestion de la session AIGUILLEUR, 06/09/2026).
        brut = runtime_config.keep_alive_defaut().strip()
        if not brut:
            return "30m"                              # une valeur vide serait refusée aussi
        return int(brut) if re.fullmatch("-?[0-9]+", brut) else brut

    @staticmethod
    def _options(**extra: int | float | str) -> dict[str, int | float | str]:
        """
        `options` Ollama communes à toutes les générations : `num_ctx` explicite, pour ne plus
        dépendre de `OLLAMA_CONTEXT_LENGTH` sur le PC-GAME. Avec le défaut serveur (4096), un
        prompt long était tronqué par le DÉBUT — les consignes disparaissaient et l'enrichissement
        rendait un JSON vide (1 220 docs, 16/09/2026). Envoyé aussi au pré-chargement : un
        `num_ctx` qui varie d'un appel à l'autre force Ollama à recharger le modèle.
        """
        options = dict(extra)
        if runtime_config.num_ctx() > 0:
            options.setdefault("num_ctx", runtime_config.num_ctx())   # un num_ctx explicite gagne
        return options

    @staticmethod
    def _signaler_rechargement(model: str | None, data: dict) -> bool:
        """
        Le modèle ÉPINGLÉ vient-il d'être rechargé ? Il est censé rester résident (`keep_alive -1`) :
        un chargement long pendant une génération veut presque toujours dire qu'un autre client l'a
        chargé avec un autre `num_ctx` (Ollama recharge à chaque changement). Seul symptôme visible
        d'une divergence OLLAMA_NUM_CTX ≠ OLLAMA_CONTEXT_LENGTH — autrement silencieuse.
        """
        pinned = runtime_config.modele_epingle().split(":")[0].lower()
        if not model or not pinned or model.split(":")[0].lower() != pinned:
            return False
        secondes = (data.get("load_duration") or 0) / 1e9
        if secondes < _SEUIL_RECHARGEMENT_S:
            return False
        log.warning("Modèle épinglé rechargé pendant une génération — contexte divergent ?",
                    modele=model, chargement_s=round(secondes, 1), num_ctx=runtime_config.num_ctx(),
                    action="Aligner OLLAMA_NUM_CTX (Matothèque) et OLLAMA_CONTEXT_LENGTH (machine Ollama)")
        return True

    def _get_client(self) -> "http_partage.VueClient":
        """
        Client HTTP vers Ollama, avec des délais **dissociés** :

        - `connect` court (10 s) : un hôte injoignable doit échouer vite, pas au bout d'une heure ;
        - `read` long (`ollama_timeout`) : c'est le silence AVANT le premier octet qui compte. Le
          chargement à froid d'un gros modèle (43 Go pour Qwen3.6-35B) ne renvoie rien pendant
          plusieurs minutes ; avec un `read` unique de 5 min, on abandonnait juste avant que le
          modèle soit prêt — `ReadTimeout('')`, message vide, constaté en prod le 21/07. Une fois
          les tokens partis, chaque morceau réarme le compteur : ce délai ne borne pas la durée
          totale de génération.
        """
        # Pool partagé (étape 16) : un client par processus ; URL, délai et en-têtes (identité AIGUILLEUR,
        # usage et priorité lus ICI, à l'appel) restent propres à chaque vue.
        return http_partage.vue(
            "ollama",
            base_url=self.base_url,
            timeout=httpx.Timeout(self.timeout, connect=10.0),
            headers=entetes_projet(),   # identité auprès de la passerelle AIGUILLEUR
        )

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=5, max=30),
        retry=_decision(_rejouable),
    )
    async def generate(
        self,
        prompt: str,
        model: str | None = None,
        system: str | None = None,
        stream: bool = False,
        format: str | None = None,
        images: list[str] | None = None,
        num_predict: int | None = None,
        keep_alive: int | str | None = None,
        options: dict | None = None,
        rejouer_apres_attente: bool = True,
        attente_max: float | None = None,
    ) -> str:
        """
        Génère une réponse LLM (mode non-streaming).
        `options` : réglages Ollama en plus (ex. pénalité de répétition après une boucle).

        Args:
            prompt: Prompt utilisateur
            model: Modèle Ollama (défaut : réglage `default_model`)
            system: Prompt système (optionnel)
            stream: Si True, utiliser generate_stream() à la place
            images: Images en base64 (modèles vision : glm-ocr, llava…) — OCR / description
            attente_max: secondes accordées au PREMIER mot (geste attendu à l'écran) ; au-delà,
                `CarteOccupee` sans second essai. None = comportement habituel.
            num_predict: plafond de tokens produits. Sans lui, un prompt qui remplit presque le
                contexte fait « glisser » la fenêtre et le modèle peut écrire sans fin, en bloquant
                la file d'Ollama (grille d'analyse, 01/10/2026 : 300 s puis 504, à chaque appel).

        Returns:
            Texte généré complet
        """
        model = model or runtime_config.effective("default_model")
        if est_geco(model):
            if images:
                raise ErreurGeco("GECO ne traite que du texte : les images ne peuvent pas lui être envoyées.", 400)
            return await self._generate_geco(prompt, model, system, num_predict)
        # Un usage confié à l'AIGUILLEUR part sous son alias `usage:<intention>` : c'est la passerelle qui
        # choisit le modèle (services/intentions.py). Le vrai nom revient dans la réponse.
        model = intentions.modele_envoye(model, self.base_url)
        intentions.oublier_reponse()
        log.info("Génération Ollama", modele=model, nb_chars_prompt=len(prompt), nb_images=len(images or []))

        payload: dict = {"model": model, "prompt": prompt, "stream": False,
                         "keep_alive": self._keep_alive_for(model) if keep_alive is None else keep_alive}
        reglages = dict(self._options() or {})
        reglages.update(options or {})
        if num_predict:
            reglages["num_predict"] = num_predict
        if reglages:
            payload["options"] = reglages
        if system:
            payload["system"] = system
        if format:
            payload["format"] = format  # ex. "json" → Ollama garantit une sortie JSON valide
        if images:
            payload["images"] = images  # base64 (sans préfixe data:) pour modèles vision

        async def local(entetes: dict[str, str]) -> dict:
            async with self._get_client() as client:
                if attente_max:
                    return await carte_occupee.generer_sans_attendre(client, payload, attente_max)
                response = await client.post("/api/generate", json=payload, **({"headers": entetes} if entetes else {}))
                response.raise_for_status()
                return response.json()

        entetes = {} if images else geco_secours.entetes()
        relais = None
        try:
            try:
                data = await local(entetes)
            except Exception as e:
                relais = None if images else await geco_secours.relais(e)   # carte saturée : GECO, si permis
                if relais is None:
                    if not (entetes and geco_secours.refus_rapide(e)):
                        raise
                    data = await local({})
        except Exception as e:
            await ia_echecs.noter(model, "generate", e, base_url=self.base_url)
            raise
        if relais is not None:
            return await self._generate_geco(prompt, relais[1], system, num_predict, relais[0])

        texte = data.get("response", "")
        intentions.noter_reponse(data.get("model"))
        self._signaler_rechargement(intentions.modele_repondu(model), data)
        log.info("Génération OK", modele=intentions.modele_repondu(model), nb_chars_reponse=len(texte))
        return texte

    async def generate_stream(
        self,
        prompt: str,
        model: str | None = None,
        system: str | None = None,
        think: bool | None = None,
        num_predict: int | None = None,
    ) -> AsyncGenerator[str, None]:
        """
        Génère une réponse LLM en streaming (pour SSE).

        `num_predict` : plafond de tokens produits, comme pour `generate()` (GECO : `max_tokens`).

        `think` : contrôle Ollama du **raisonnement visible**. `False` demande une réponse
        directe, sans « chain-of-thought ». Utile pour les modèles de raisonnement (Qwen3.6-35B…)
        qui déversent sinon leur réflexion — souvent en anglais — dans la sortie. **Agnostique du
        modèle** : Ollama l'ignore pour les modèles qui n'en ont pas (vérifié sur llama3.1 /
        ministral-3, aucune erreur), donc il reste valable si l'on change de modèle dans les
        Paramètres. `None` = on ne transmet rien (comportement Ollama par défaut).

        Yields:
            Morceaux de texte au fur et à mesure
        """
        model = model or runtime_config.effective("default_model")
        if est_geco(model):
            async with aclosing(self._stream_geco(self._messages_geco(prompt, system), model,
                                                  num_predict=num_predict)) as flux:
                async for morceau in flux:
                    yield morceau
            return
        model = intentions.modele_envoye(model, self.base_url)   # intention : la passerelle choisit
        log.info("Génération streaming Ollama", modele=model, think=think)

        # `keep_alive` était OUBLIÉ ici — seuls `generate()` et les embeddings le passaient. Le
        # modèle des RAPPORTS retombait donc sur le défaut d'Ollama (5 min) et se faisait
        # décharger entre deux usages : la requête suivante devait recharger le modèle à froid
        # (43 Go pour Qwen3.6-35B), au risque de dépasser le délai d'un proxy intermédiaire.
        # Constaté en prod le 21/07 : deux rapports réussis, puis échec ~1 h 45 plus tard.
        payload: dict = {"model": model, "prompt": prompt, "stream": True,
                         "keep_alive": self._keep_alive_for(model)}
        options = dict(self._options() or {})
        if num_predict:
            options["num_predict"] = num_predict
        if options:
            payload["options"] = options
        if system:
            payload["system"] = system
        if think is not None:
            payload["think"] = think

        async def local(entetes: dict[str, str]) -> AsyncGenerator[str, None]:
            async with self._get_client() as client:
                async with client.stream("POST", "/api/generate", json=payload,
                                         **({"headers": entetes} if entetes else {})) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line:
                            data = json.loads(line)
                            if chunk := data.get("response"):
                                yield chunk
                            if data.get("done"):
                                self._signaler_rechargement(model, data)   # stats sur le dernier morceau
                                break

        def geco(modele: str, secours: geco_secours.Secours) -> AsyncGenerator[str, None]:
            return self._stream_geco(self._messages_geco(prompt, system), modele, num_predict=num_predict, secours=secours)

        async with aclosing(self._flux_ou_relais(local, geco, model, "stream")) as flux:
            async for morceau in flux:
                yield morceau

    async def _flux_ou_relais(self, local, geco, model: str, operation: str) -> AsyncGenerator[str, None]:
        """
        Flux local, relayé par GECO si la carte est saturée (`geco_secours`). Le statut HTTP est connu avant le
        premier mot : un flux commencé n'est jamais rejoué. GECO indisponible après un 503 : nouvel essai local,
        sans l'en-tête qui demande un refus rapide.
        """
        entetes = geco_secours.entetes()
        for essai in ([entetes, {}] if entetes else [{}]):
            try:
                async with aclosing(local(essai)) as flux:
                    async for morceau in flux:
                        yield morceau
                return
            except Exception as e:   # l'arrêt d'un flux par l'appelant (GeneratorExit) n'est pas un échec
                relais = await geco_secours.relais(e)
                if relais is None and not (essai and geco_secours.refus_rapide(e)):
                    await ia_echecs.noter(model, operation, e, base_url=self.base_url)
                    raise
            if relais is not None:
                async with aclosing(geco(relais[1], relais[0])) as flux:
                    async for morceau in flux:
                        yield morceau
                return

    async def chat_stream(
        self,
        messages: list[dict],
        model: str | None = None,
        think: bool | None = None,
    ) -> AsyncGenerator[str, None]:
        """
        Dialogue LIBRE en streaming (Ollama `/api/chat`, multi-tours) — sans lien avec la GED.
        `messages` = [{role: 'system'|'user'|'assistant', content: str}, …]. Yield les morceaux
        de réponse au fil de l'eau. `think=False` évite le raisonnement déversé (modèles Qwen…).
        """
        model = model or runtime_config.effective("default_model")
        if est_geco(model):
            async with aclosing(self._stream_geco(list(messages), model, usage="chat")) as flux:
                async for morceau in flux:
                    yield morceau
            return
        model = intentions.modele_envoye(model, self.base_url)   # intention : la passerelle choisit
        log.info("Chat streaming Ollama", modele=model, nb_messages=len(messages))
        payload: dict = {"model": model, "messages": messages, "stream": True,
                         "keep_alive": self._keep_alive_for(model)}
        if options := self._options():
            payload["options"] = options
        if think is not None:
            payload["think"] = think

        async def local(entetes: dict[str, str]) -> AsyncGenerator[str, None]:
            with usage_ia("chat"):   # le client lit l'usage à sa création : rien ne reste posé entre deux yield
                client_cm = self._get_client()
            async with client_cm as client:
                async with client.stream("POST", "/api/chat", json=payload,
                                         **({"headers": entetes} if entetes else {})) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        data = json.loads(line)
                        if chunk := (data.get("message") or {}).get("content"):
                            yield chunk
                        if data.get("done"):
                            break

        def geco(modele: str, secours: geco_secours.Secours) -> AsyncGenerator[str, None]:
            return self._stream_geco(list(messages), modele, usage="chat", secours=secours)

        async with aclosing(self._flux_ou_relais(local, geco, model, "chat")) as flux:
            async for morceau in flux:
                yield morceau

    # ─── Envoi vers GECO (dialecte OpenAI, via l'AIGUILLEUR) ──────────────────────

    @staticmethod
    def _messages_geco(prompt: str, system: str | None) -> list[dict]:
        """Un prompt simple devient un message `user`, le prompt système un message `system`."""
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": prompt})
        return messages

    @staticmethod
    def _exiger_methode_locale(model: str | None, methode: str) -> None:
        """Les méthodes qui ne parlent qu'à Ollama (embeddings, préchauffage…) refusent un `geco/…`."""
        if est_geco(model):
            raise ErreurGeco(f"{methode} : un modèle GECO ne peut pas être utilisé ici "
                             "(texte seulement, Ollama local requis).", 400)

    @staticmethod
    def _delai_geco() -> float:
        """Délai de lecture GECO (réglage `geco_timeout_s`, défaut 300 s, borné [10, 3600])."""
        try:
            return max(10.0, min(float(runtime_config.effective("geco_timeout_s") or 300), 3600.0))
        except (TypeError, ValueError):
            return 300.0

    async def _preparer_geco(self, messages: list[dict], model: str, stream: bool, num_predict: int | None,
                             usage: str | None,
                             secours: geco_secours.Secours | None = None) -> tuple[bytes, float]:
        """
        Toutes les barrières, dans l'ordre, puis le journal. Rend `(corps JSON en octets UTF-8, délai)`.
        Lève `ErreurGeco` AVANT tout envoi si une condition manque. `secours` : relais d'une demande locale
        refusée par une carte saturée ; le réglage du relais remplace alors le bouton « IA GECO ».
        """
        origine = secours.origine if secours else _SORTIE_GECO.get()
        if not origine:     # liste blanche : seul un contexte ouvert par une route interactive / le worker
            raise ErreurGeco("Envoi vers GECO refusé : ce traitement n'est pas une demande interactive "
                             "(les traitements de fond restent sur l'IA locale).", 403)
        declare = usage or _USAGE_IA.get()
        if declare in USAGES_DE_FOND:
            raise ErreurGeco(f"Un modèle GECO ne peut pas servir à l'usage « {declare} » : les traitements "
                             "de fond restent sur l'IA locale.", 400)
        if secours:
            if not await geco_secours.permis_en_base():
                raise ErreurGeco("Le relais automatique vers IA GECO est désactivé : rien n'a été envoyé.", 403)
        elif await destination_en_base() != "geco":
            raise ErreurGeco("Les modèles GECO ne sont utilisables que lorsque le bouton « IA GECO » est "
                             "activé : rien n'a été envoyé.", 403)
        if not await authentification_en_base():
            raise ErreurGeco("L'IA GECO exige l'authentification active : elle est éteinte ou suspendue, "
                             "rien n'a été envoyé.", 403)
        corps: dict = {"model": model, "messages": messages, "stream": stream}
        if num_predict:
            corps["max_tokens"] = num_predict
        texte = json.dumps(corps, ensure_ascii=False)
        octets = texte.encode("utf-8")        # sérialisé UNE fois : on mesure ET on poste ces octets
        if len(octets) > PLAFOND_GECO_OCTETS:
            raise ErreurGeco("La demande dépasse 32 Mio : l'AIGUILLEUR la refuserait. Réduisez le nombre "
                             "ou la taille des documents.", 413)
        # Fail-closed : pas de trace, pas d'envoi. Jamais de contenu ni de nom de document.
        from services import audit
        try:
            await audit.emit_strict(
                "sortie_geco", "info", acteur="worker" if origine.startswith("job:") else "api", cible=origine,
                message=f"Envoi vers GECO ({model}) : {len(messages)} message(s), {len(texte)} caractère(s)",
                detail={"origine": origine, "modele": model, "usage": declare, "nb_messages": len(messages),
                        "nb_caracteres": len(texte), "nb_octets": len(octets),
                        **({"motif": secours.motif} if secours else {})})
        except Exception as e:  # noqa: BLE001
            log.error("Journal d'envoi GECO impossible — envoi refusé", erreur=type(e).__name__)
            raise ErreurGeco("Le journal d'activité est indisponible : l'envoi vers GECO est refusé "
                             "(aucune sortie sans trace).", 503) from None
        return octets, self._delai_geco()

    def _client_geco(self, delai: float, usage: str | None) -> httpx.AsyncClient:
        """Client propre à GECO : délais dédiés, jamais de redirection, signal de sortie `X-AI-Sortie: geco`."""
        if usage:
            with usage_ia(usage):   # le client lit l'usage à sa création
                entetes = entetes_projet()
        else:
            entetes = entetes_projet()
        entetes["X-AI-Sortie"] = "geco"    # posé ICI seulement : jamais dans `entetes_projet()`
        return httpx.AsyncClient(base_url=self.base_url, headers=entetes, follow_redirects=False,
                                 timeout=httpx.Timeout(connect=10.0, read=delai, write=delai, pool=10.0))

    @staticmethod
    def _echec_reseau(exc: Exception) -> ErreurGeco:
        log.warning("Envoi GECO impossible", erreur=type(exc).__name__)   # jamais str(exc) : httpx y met l'adresse
        if isinstance(exc, httpx.TimeoutException):
            return ErreurGeco("GECO n'a pas répondu à temps : la requête a été abandonnée.", 504)
        return ErreurGeco("L'AIGUILLEUR ne répond pas : la requête GECO n'a pas abouti.", 503)

    @staticmethod
    async def _noter_echec_geco(model: str, operation: str, exc: ErreurGeco, base_url: str) -> None:
        """Échec GECO dans `ia_echecs` comme les échecs locaux (message français, jamais de contenu)."""
        nature = {504: "delai", 503: "connexion"}.get(exc.status_code, "http" if exc.status_code != 413 else "autre")
        await ia_echecs.noter(model, operation, nature=nature, message=str(exc), base_url=base_url)

    @staticmethod
    def _texte_reponse(donnees) -> str:
        """Texte d'une réponse NON-flux (`choices[0].message.content`) ; clé `error` ou vide → ErreurGeco 502."""
        if not isinstance(donnees, dict):
            raise ErreurGeco("Réponse inattendue de l'AIGUILLEUR (GECO).", 502)
        if donnees.get("error"):
            raise ErreurGeco("GECO a répondu par une erreur : le modèle n'a pas pu répondre. Réessayez plus tard.", 502)
        choix = (donnees.get("choices") or [None])[0]
        if not isinstance(choix, dict):
            raise ErreurGeco("Réponse inattendue de l'AIGUILLEUR (GECO).", 502)
        if choix.get("finish_reason") in ("length", "content_filter"):
            log.warning("Réponse GECO tronquée ou filtrée", finish_reason=choix.get("finish_reason"))
        contenu = (choix.get("message") or {}).get("content")
        if not isinstance(contenu, str) or not contenu:
            raise ErreurGeco("Réponse vide de GECO.", 502)
        return contenu

    @staticmethod
    async def _corps_erreur(response: httpx.Response) -> bytes:
        """Début (64 Kio max) du corps d'un refus : sert à lire le CODE, jamais relayé."""
        morceaux = bytearray()
        try:
            async for m in response.aiter_bytes():
                morceaux.extend(m)
                if len(morceaux) > 65536:
                    break
        except Exception:  # noqa: BLE001 — le code est un plus
            pass
        return bytes(morceaux)

    async def _generate_geco(self, prompt: str, model: str, system: str | None, num_predict: int | None,
                             secours: geco_secours.Secours | None = None) -> str:
        octets, delai = await self._preparer_geco(self._messages_geco(prompt, system), model, False, num_predict, None,
                                                  secours)
        log.info("Génération GECO", modele=model, nb_chars_prompt=len(prompt))
        try:
            async with asyncio.timeout(delai):     # délai TOTAL = le réglage
                async with self._client_geco(delai, None) as client:
                    async with client.stream("POST", "/v1/chat/completions", content=octets,
                                             headers={"Content-Type": "application/json"}) as response:
                        if response.status_code != 200:
                            raise erreur_http_geco(response.status_code, await self._corps_erreur(response))
                        corps = bytearray()
                        async for m in response.aiter_bytes():
                            corps.extend(m)
                            if len(corps) > PLAFOND_LECTURE_OCTETS:
                                raise ErreurGeco("Réponse de GECO trop volumineuse : abandon.", 502)
            try:
                texte = self._texte_reponse(json.loads(bytes(corps)))
            except ValueError:
                raise ErreurGeco("Réponse illisible de l'AIGUILLEUR (GECO).", 502) from None
        except ErreurGeco as e:
            await self._noter_echec_geco(model, "generate", e, self.base_url)
            raise
        except (httpx.HTTPError, httpx.StreamError, httpx.InvalidURL, TimeoutError) as e:
            erreur = self._echec_reseau(e if not isinstance(e, TimeoutError) else httpx.ReadTimeout("délai total"))
            await self._noter_echec_geco(model, "generate", erreur, self.base_url)
            raise erreur from None
        log.info("Génération GECO OK", modele=model, nb_chars_reponse=len(texte))
        return texte

    async def _stream_geco(self, messages: list[dict], model: str,
                           usage: str | None = None, num_predict: int | None = None,
                           secours: geco_secours.Secours | None = None) -> AsyncGenerator[str, None]:
        """
        Flux SSE OpenAI (`data: {...}` puis `data: [DONE]`) relayé en morceaux de texte. Lecture par
        OCTETS, décodage UTF-8 incrémental, découpe sur `\n` SEULEMENT (U+2028 & co. restent dans le
        texte). Statut ≠ 200 = erreur ; content-type ≠ event-stream = réponse non-flux ; ligne `error`,
        flux sans texte, octets cumulés > 8 Mio = ErreurGeco.
        """
        octets, delai = await self._preparer_geco(messages, model, True, num_predict, usage, secours)
        log.info("Génération streaming GECO", modele=model, nb_messages=len(messages))
        recu = 0
        decodeur = codecs.getincrementaldecoder("utf-8")(errors="replace")
        tampon = ""
        yield_total = 0

        def lire_ligne(ligne: str) -> tuple[str | None, bool]:
            """(texte, fin) d'une ligne SSE."""
            ligne = ligne.rstrip("\r")
            if not ligne.startswith("data:"):
                return None, False
            brut = ligne[5:].strip()
            if brut == "[DONE]":
                return None, True
            try:
                donnees = json.loads(brut)
            except ValueError:
                return None, False
            if not isinstance(donnees, dict):
                return None, False
            if donnees.get("error"):
                raise ErreurGeco("GECO a répondu par une erreur en cours de réponse : le modèle n'a pas pu "
                                 "répondre. Réessayez plus tard.", 502)
            choix = (donnees.get("choices") or [None])[0]
            if not isinstance(choix, dict):
                return None, False
            if choix.get("finish_reason") in ("length", "content_filter"):
                log.warning("Réponse GECO tronquée ou filtrée", finish_reason=choix.get("finish_reason"))
            contenu = (choix.get("delta") or {}).get("content")
            if not isinstance(contenu, str):
                contenu = (choix.get("message") or {}).get("content")
            return (contenu if isinstance(contenu, str) and contenu else None), False

        try:
            async with asyncio.timeout(delai * 2):    # délai TOTAL d'un flux : 2 × le délai de lecture
                async with self._client_geco(delai, usage) as client:
                    async with client.stream("POST", "/v1/chat/completions", content=octets,
                                             headers={"Content-Type": "application/json"}) as response:
                        if response.status_code != 200:
                            raise erreur_http_geco(response.status_code, await self._corps_erreur(response))
                        en_flux = "text/event-stream" in response.headers.get("content-type", "").lower()
                        corps = bytearray()
                        fini = False
                        async for morceau_octets in response.aiter_bytes():
                            recu += len(morceau_octets)
                            if recu > PLAFOND_LECTURE_OCTETS:
                                raise ErreurGeco("Réponse de GECO trop volumineuse : abandon.", 502)
                            if not en_flux:
                                corps.extend(morceau_octets)
                                continue
                            tampon += decodeur.decode(morceau_octets)
                            while "\n" in tampon and not fini:
                                ligne, tampon = tampon.split("\n", 1)
                                texte, fini = lire_ligne(ligne)
                                if texte:
                                    yield_total += 1
                                    yield texte
                            if fini:
                                break
                        if not en_flux:
                            try:
                                texte_complet = self._texte_reponse(json.loads(bytes(corps)))
                            except ValueError:
                                raise ErreurGeco("Réponse illisible de l'AIGUILLEUR (GECO).", 502) from None
                            yield_total += 1
                            yield texte_complet
                        elif not fini:
                            tampon += decodeur.decode(b"", final=True)
                            if tampon.strip():      # dernière ligne sans `\n` final
                                texte, _ = lire_ligne(tampon)
                                if texte:
                                    yield_total += 1
                                    yield texte
            if yield_total == 0:
                raise ErreurGeco("Réponse vide de GECO.", 502)
        except ErreurGeco as e:
            await self._noter_echec_geco(model, "chat" if usage == "chat" else "stream", e, self.base_url)
            raise
        except (httpx.HTTPError, httpx.StreamError, httpx.InvalidURL, TimeoutError) as e:
            erreur = self._echec_reseau(e if not isinstance(e, TimeoutError) else httpx.ReadTimeout("délai total"))
            await self._noter_echec_geco(model, "chat" if usage == "chat" else "stream", erreur, self.base_url)
            raise erreur from None












