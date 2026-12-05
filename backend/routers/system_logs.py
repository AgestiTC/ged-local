"""
Routeur Système — sauvegardes de la base et lecture du journal applicatif (/logs/tail).

Découpé de routers/system.py (plan cohérence-structure, étape 14, lot C) : chemins inchangés.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from config import get_settings
from logger import get_logger


log = get_logger(__name__)
settings = get_settings()
router = APIRouter()


@router.post("/system/backup-db", tags=["Système"])
async def backup_db() -> dict:
    """Crée une **sauvegarde** de la base (pg_dump, format restaurable) dans `storage/backups/`."""
    from services import backup
    try:
        return {"ok": True, **(await backup.dump())}
    except backup.SauvegardeEnCours as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Sauvegarde échouée : {exc}")


@router.get("/system/backups", tags=["Système"])
async def list_backups() -> dict:
    """Liste les sauvegardes disponibles."""
    from services import backup
    return {"backups": backup.liste()}


@router.get("/system/backups/{fichier}", tags=["Système"])
async def download_backup(fichier: str):
    """Télécharge un fichier de sauvegarde. Garde-fou anti-traversée : nom simple `*.dump` dans BACKUP_DIR."""
    from fastapi.responses import FileResponse
    from services import backup
    # Sécurité : refuse tout séparateur de chemin / remontée, n'autorise qu'un .dump du dossier de backups.
    if "/" in fichier or "\\" in fichier or ".." in fichier or not fichier.endswith(".dump"):
        raise HTTPException(status_code=400, detail="Nom de fichier invalide")
    chemin = backup.BACKUP_DIR / fichier
    if not chemin.is_file():
        raise HTTPException(status_code=404, detail="Sauvegarde introuvable")
    return FileResponse(str(chemin), filename=fichier, media_type="application/octet-stream")


def _tail(path: Path, n: int) -> tuple[list[str], dict]:
    """
    `n` dernières lignes + DIAGNOSTIC du fichier.

    ⚠️ Avant, cette fonction renvoyait `[]` aussi bien pour un fichier **absent**, **illisible**
    que **vide** → la page Logs était incapable de signaler qu'elle était aveugle (la prod n'a
    produit aucun log pendant des jours sans que rien ne l'indique). On renvoie donc l'état.
    """
    diag: dict = {"existe": False, "taille_octets": 0, "lisible": False, "erreur": None}
    if not path.exists():
        diag["erreur"] = "fichier absent"
        return [], diag
    diag["existe"] = True
    try:
        taille = path.stat().st_size
        diag["taille_octets"] = taille
        # Lecture par la FIN : on ne charge que les derniers Ko. `readlines()` chargeait TOUT le
        # fichier en mémoire (261 Mo constatés) juste pour afficher 100 lignes.
        bloc = min(taille, max(n, 1) * 2048 + 8192)      # ~2 Ko par ligne, large marge
        with path.open("rb") as f:
            f.seek(taille - bloc)
            brut = f.read(bloc)
        texte = brut.decode("utf-8", errors="replace")
        lignes = texte.splitlines()
        if bloc < taille and lignes:
            lignes = lignes[1:]      # 1re ligne probablement tronquée par le seek
        diag["lisible"] = True
        if not lignes:
            diag["erreur"] = "fichier vide"
        return lignes[-n:], diag
    except OSError as exc:
        diag["erreur"] = f"lecture impossible : {exc}"
        return [], diag


@router.get("/logs/tail", tags=["Système"])
async def logs_tail(
    lines: int = Query(default=100, ge=1, le=2000, description="Nombre de lignes à retourner"),
) -> dict:
    """
    Retourne les dernières lignes du log applicatif.

    NOTE : le modèle prévoit une protection « admin » sur cet endpoint.
    DocFlow AI n'a pas encore d'authentification ; la protection devra être
    ajoutée en même temps que le module auth (cf. ROADMAP).
    """
    from logger import etat_fichier_log

    etat = etat_fichier_log()      # le handler fichier a-t-il vraiment été branché ?
    log_file = settings.log_file
    if not log_file:
        return {"lines": [], "count": 0, "source": None, "diagnostic": {
            "actif": False, "erreur": "LOG_FILE non configuré",
            "conseil": "Définir LOG_FILE (ex. /app/logs/docflow-backend.log) et monter ./logs.",
        }}

    path = Path(log_file)
    tail, diag = _tail(path, lines)
    # « aveugle » = on ne peut RIEN montrer alors que des logs devraient exister.
    aveugle = not tail and (not etat.get("actif") or not diag.get("existe") or diag.get("taille_octets") == 0)
    conseil = None
    if aveugle:
        if not etat.get("actif"):
            conseil = ("Le handler fichier n'est PAS actif : les logs partent uniquement sur la sortie "
                       "standard (docker logs). Vérifie les droits du montage ./logs (conteneur = uid 10001) "
                       "puis redémarre le service.")
        elif not diag.get("existe"):
            conseil = "Le fichier n'existe pas encore — il sera créé au prochain message journalisé."
        else:
            conseil = "Le fichier existe mais est vide (aucun message écrit depuis le démarrage)."
    return {
        "lines": tail, "count": len(tail), "source": str(path),
        "diagnostic": {**diag, "actif": etat.get("actif"), "erreur_handler": etat.get("erreur"),
                       "aveugle": aveugle, "conseil": conseil},
    }
