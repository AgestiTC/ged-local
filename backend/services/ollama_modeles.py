"""
Service Ollama — inventaire et gestion des modèles (étape 14 bis : découpé de `ollama_service.py`)
================================================================================================
Modèles chargés, pré-chargement, liste des modèles installés, nouveautés du registre, téléchargement,
santé du serveur. Mixin hérité par `OllamaService` : `_get_client`, `_keep_alive_for`, `_options` viennent de lui.
"""


import httpx

from logger import get_logger
from services import runtime_config
from services.ollama_erreurs import est_geco

log = get_logger(__name__)


class ModelesMixin:
    """Gestion des modèles du serveur Ollama."""

    async def is_loaded(self, model: str) -> bool:
        """Le modèle est-il déjà résident en mémoire ? (via /api/ps)."""
        try:
            async with self._get_client() as client:
                resp = await client.get("/api/ps")
                resp.raise_for_status()
                charges = {m.get("name") for m in resp.json().get("models", [])}
            return model in charges
        except Exception:  # noqa: BLE001 — l'absence d'info ne doit pas bloquer le prewarm
            return False


    async def warm(self, model: str) -> bool:
        """
        Charge le modèle en mémoire et l'y maintient (`keep_alive`), sans rien générer d'utile
        (`num_predict=0` → Ollama charge le modèle puis rend la main). Sert au pré-chargement du
        gros modèle de rapport pour éviter un rechargement à froid au 1er usage. Best effort.
        """
        self._exiger_methode_locale(model, "warm")
        try:
            async with self._get_client() as client:
                resp = await client.post("/api/generate", json={
                    "model": model, "prompt": "", "stream": False,
                    "keep_alive": self._keep_alive_for(model),
                    "options": self._options(num_predict=0),
                })
                resp.raise_for_status()
            return True
        except Exception as e:  # noqa: BLE001
            log.warning("Pré-chargement du modèle échoué", modele=model, erreur=str(e) or type(e).__name__)
            return False


    async def list_models(self) -> list[str]:
        """Retourne la liste des noms de modèles Ollama disponibles."""
        async with self._get_client() as client:
            response = await client.get("/api/tags")
            response.raise_for_status()
            data = response.json()
        return [m["name"] for m in data.get("models", []) if not self._modele_geco_dans_tags(m.get("name"))]


    @staticmethod
    def _modele_geco_dans_tags(nom: str | None) -> bool:
        """
        `/api/tags` ne doit JAMAIS porter un modèle GECO (l'AIGUILLEUR s'y engage). S'il en renvoie un,
        on l'écarte — jamais « installé », jamais candidat — et on le dit fort.
        """
        if est_geco(nom):
            log.error("Modèle GECO renvoyé par /api/tags : écarté (l'AIGUILLEUR ne devrait jamais en renvoyer)",
                      modele=nom)
            return True
        return False


    async def list_models_detailed(self) -> list[dict]:
        """Retourne les modèles installés avec leur taille (nom + octets + famille)."""
        async with self._get_client() as client:
            response = await client.get("/api/tags")
            response.raise_for_status()
            data = response.json()
        modeles = []
        for m in data.get("models", []):
            if self._modele_geco_dans_tags(m.get("name")):
                continue
            details = m.get("details") or {}
            modeles.append({
                "name": m.get("name"),
                "size": m.get("size", 0),
                "digest": m.get("digest", ""),
                "famille": details.get("family"),
                "parametres": details.get("parameter_size"),
            })
        modeles.sort(key=lambda x: x["name"] or "")
        return modeles


    @staticmethod
    def _registry_ref(name: str) -> tuple[str, str]:
        """Décompose 'mistral:latest' → ('library/mistral', 'latest')."""
        repo, _, tag = name.partition(":")
        tag = tag or "latest"
        if "/" not in repo:
            repo = f"library/{repo}"
        return repo, tag


    async def voit_les_images(self, name: str) -> bool:
        """Le modèle accepte-t-il des images (`capabilities` d'Ollama) ? Un modèle de texte les ignore sans le dire."""
        async with self._get_client() as client:
            response = await client.post("/api/show", json={"model": name})
        if response.status_code == 404:
            return False
        response.raise_for_status()
        return "vision" in (response.json().get("capabilities") or [])


    async def check_update(self, name: str, local_digest: str) -> bool | str:
        """
        Compare le digest local au manifest du registre Ollama.
        Returns:
          - True         → mise à jour disponible
          - False        → à jour
          - "absent"     → modèle hors registre (import perso, hf.co/…) : pas de version de référence
          - "injoignable"→ registre Ollama non joignable (réseau)
        (On distingue « absent » de « injoignable » pour un affichage clair côté UI.)
        """
        import hashlib

        repo, tag = self._registry_ref(name)
        url = f"https://registry.ollama.ai/v2/{repo}/manifests/{tag}"
        headers = {"Accept": "application/vnd.docker.distribution.manifest.v2+json"}
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(url, headers=headers)
            if resp.status_code != 200:
                return "absent"  # 404 → modèle custom / hors registre
            remote_digest = hashlib.sha256(resp.content).hexdigest()
            return remote_digest != (local_digest or "")
        except Exception as exc:
            log.warning("Vérif MAJ impossible", modele=name, erreur=str(exc))
            return "injoignable"


    async def pull_stream(self, name: str):
        """
        Télécharge / met à jour un modèle (ollama pull) en streaming.
        Yield les lignes de progression brutes (NDJSON) renvoyées par Ollama.
        """
        # Le pull NE PASSE PAS par la passerelle : AIGUILLEUR ne relaie pas `/api/pull` (404), le
        # téléchargement de modèles appartenant à un updater dédié à egress restreint. On vise donc
        # Ollama en direct, par un réglage distinct — modifiable depuis Paramètres, et dont le
        # défaut est l'adresse d'environnement, donc juste même si personne ne le renseigne.
        url_directe = runtime_config.effective("ollama_direct_url") or self.base_url
        log.info("Pull modèle Ollama", modele=name, url=url_directe)
        # Pas de timeout court : un pull peut être long.
        async with httpx.AsyncClient(base_url=url_directe, timeout=None) as client:
            async with client.stream("POST", "/api/pull", json={"model": name, "stream": True}) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line.strip():
                        yield line


    async def delete_model(self, name: str) -> None:
        """
        Supprime un modèle installé (`ollama rm`). Même adresse DIRECTE que le téléchargement :
        l'AIGUILLEUR ne relaie pas la gestion des modèles. Lève `FileNotFoundError` si Ollama ne
        connaît pas ce modèle ; toute autre réponse d'erreur remonte telle quelle (`HTTPStatusError`).
        Ollama est partagé (JARVIS, Foulée) : l'appelant journalise, ici on n'agit que sur demande.
        """
        url_directe = runtime_config.effective("ollama_direct_url") or self.base_url
        log.info("Suppression modèle Ollama", modele=name, url=url_directe)
        async with httpx.AsyncClient(base_url=url_directe, timeout=self.timeout) as client:
            response = await client.request("DELETE", "/api/delete", json={"model": name})
        if response.status_code == 404:
            raise FileNotFoundError(name)
        response.raise_for_status()


    async def check_health(self) -> bool:
        """Vérifie qu'Ollama est disponible."""
        try:
            async with self._get_client() as client:
                response = await client.get("/api/tags")
                return response.status_code == 200
        except Exception as e:
            log.warning("Ollama non disponible", erreur=str(e))
            return False
