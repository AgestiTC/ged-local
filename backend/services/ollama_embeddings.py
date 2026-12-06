"""
Service Ollama — embeddings (étape 14 bis : découpé de `ollama_service.py`)
==========================================================================
`embed` (un texte, `/api/embeddings`) et `embed_many` (un paquet, `/api/embed`). Mixin hérité par
`OllamaService` : `_get_client`, `_keep_alive_for`, `base_url` viennent de lui.
"""


import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from logger import get_logger
from services import ia_echecs, runtime_config
from services.ollama_contexte import usage_ia
from services.ollama_erreurs import (
    EmbedLotNonSupporte,
    _decision,
    _rejouable,
    _rejouable_par_paquet,
)

log = get_logger(__name__)


class EmbeddingsMixin:
    """Calcul de vecteurs d'embedding."""

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=_decision(_rejouable),
    )
    async def embed(self, text: str, model: str | None = None, timeout: float | None = None,
                    rejouer_apres_attente: bool = True) -> list[float]:
        """
        Calcule le vecteur d'embedding d'un texte.

        Args:
            text: Texte à encoder
            model: Modèle d'embedding (défaut : modèle d'embeddings effectif)
            timeout: plafond (s) pour CET appel — court côté recherche (fail-fast → repli texte) ;
                     None = timeout long par défaut (indexation, où l'on veut attendre le modèle).

        Returns:
            Vecteur d'embedding (liste de floats)
        """
        model = model or runtime_config.modele_embeddings()
        self._exiger_methode_locale(model, "embed")
        log.debug("Calcul embedding", modele=model, nb_chars=len(text))

        try:
            with usage_ia("embeddings"):   # le client lit l'usage à sa création
                client_cm = self._get_client()
            async with client_cm as client:
                kw = {"timeout": timeout} if timeout is not None else {}
                response = await client.post(
                    "/api/embeddings",
                    json={"model": model, "prompt": text, "keep_alive": self._keep_alive_for(model)},
                    **kw,
                )
                response.raise_for_status()
                data = response.json()
        except Exception as e:
            await ia_echecs.noter(model, "embed", e, base_url=self.base_url)
            raise

        embedding = data.get("embedding", [])
        if not embedding:
            # Vecteur vide : l'appelant tente le modèle de repli (audit M12) — sans ce témoin, un
            # modèle d'embedding muet ne se voyait nulle part.
            await ia_echecs.noter(model, "embed", nature="vide", message="vecteur vide renvoyé",
                                  base_url=self.base_url)
        log.debug("Embedding OK", modele=model, dimension=len(embedding))
        return embedding


    @staticmethod
    def _lot_refuse(response: httpx.Response) -> bool:
        """
        Le serveur ne connaît-il PAS `/api/embed` (Ollama ancien, proxy qui ne relaie pas la route) ?
        405 : sans ambiguïté. 404 : ambigu — Ollama répond AUSSI 404 quand c'est le MODÈLE qui est
        absent (`{"error":"model ... not found"}`) ; ce cas-là est un vrai échec (repli de modèle
        côté appelant), pas une route inconnue (repli sur l'appel unitaire).
        """
        if response.status_code == 405:
            return True
        if response.status_code != 404:
            return False
        try:
            erreur = str((response.json() or {}).get("error", "")).lower()
        except Exception:  # noqa: BLE001 — corps non JSON (« 404 page not found ») = route inconnue
            return True
        return not ("model" in erreur and "not found" in erreur)


    # Un paquet rejoué, c'est jusqu'à 32 textes recalculés d'un coup : DEUX essais au plus (trois
    # pour l'appel unitaire), et AUCUN rejeu sur un délai dépassé NI sur un HTTP 504 — l'un comme
    # l'autre veut dire carte saturée ou modèle en cours de chargement (la passerelle coupe à 300 s et
    # répond 504 : 27 paquets le 12/11), et rejouer le paquet aggrave exactement ce que ce chantier
    # combat (même règle que pour Tika). Une route inconnue ne se rejoue pas non plus.
    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=_decision(_rejouable_par_paquet),
    )
    async def embed_many(self, textes: list[str], model: str | None = None,
                         timeout: float | None = None, rejouer_apres_attente: bool = True) -> list[list[float]]:
        """
        Calcule les vecteurs d'un PAQUET de textes en un seul appel (`POST /api/embed`, champ
        `input` = liste). Remplace N appels `/api/embeddings` : c'est le volume d'appels qui
        saturait la carte (plan lots IA, étape 2). Même `keep_alive`, même usage « embeddings »,
        même délai que `embed` ; nouveaux essais plus prudents (voir le décorateur).

        ⚠️ `/api/embed` renvoie des vecteurs NORMALISÉS (norme 1), l'ancien `/api/embeddings` non.
        Sans effet sur la distance cosinus (`<=>`) utilisée partout pour la recherche.

        Raises:
            EmbedLotNonSupporte: le serveur ne connaît pas `/api/embed` → l'appelant retombe sur
                l'appel unitaire. Pas de nouvel essai.

        Returns:
            Les vecteurs, dans l'ordre des textes. La COHÉRENCE (autant de vecteurs que de textes,
            aucun vide) est vérifiée par l'appelant : on rend ici ce que le serveur a répondu.
        """
        if not textes:
            return []
        model = model or runtime_config.modele_embeddings()
        self._exiger_methode_locale(model, "embed_many")
        log.debug("Calcul embeddings par paquet", modele=model, nb_textes=len(textes))

        try:
            with usage_ia("embeddings"):   # le client lit l'usage à sa création
                client_cm = self._get_client()
            async with client_cm as client:
                kw = {"timeout": timeout} if timeout is not None else {}
                response = await client.post(
                    "/api/embed",
                    json={"model": model, "input": textes, "keep_alive": self._keep_alive_for(model)},
                    **kw,
                )
                if self._lot_refuse(response):
                    raise EmbedLotNonSupporte(f"/api/embed refusé (HTTP {response.status_code})")
                response.raise_for_status()
                data = response.json()
        except EmbedLotNonSupporte:
            raise                                  # route inconnue : pas un échec du modèle, rien à consigner
        except Exception as e:
            await ia_echecs.noter(model, "embed", e, base_url=self.base_url)
            raise

        vecteurs = data.get("embeddings") or []
        if len(vecteurs) != len(textes) or not all(vecteurs):
            await ia_echecs.noter(model, "embed", nature="vide", base_url=self.base_url,
                                  message=f"{len(vecteurs)} vecteur(s) pour {len(textes)} texte(s), "
                                          "ou vecteur vide")
        log.debug("Embeddings par paquet OK", modele=model, nb_vecteurs=len(vecteurs))
        return vecteurs
