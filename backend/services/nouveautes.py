"""
Nouveautés — le CHANGELOG du dépôt, découpé version par version
===============================================================
Source : `CHANGELOG.md`, embarqué dans l'image en `/app/CHANGELOG.md` (stage « changelog » de
backend/Dockerfile) ; en développement et dans les tests, celui de la racine du dépôt.

Format attendu des titres (le fichier va du plus récent au plus ancien) :

    ## [v1.410.0] — 2026-12-26 — Titre libre (facultatif)

Les sections hors version (`## [Unreleased]`, `## Roadmap versions`) et l'en-tête du fichier sont
ignorés. Le découpage est mis en cache tant que le fichier ne change pas.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

_ICI = Path(__file__).resolve().parent.parent          # backend/ (ou /app dans l'image)
EMPLACEMENTS: tuple[Path, ...] = (_ICI / "CHANGELOG.md", _ICI.parent / "CHANGELOG.md")

_TITRE = re.compile(
    r"^## \[v?(\d+\.\d+\.\d+)\]\s*(?:[—–-]\s*(\d{4}-\d{2}-\d{2}))?\s*(?:[—–-]\s*(.+?))?\s*$")


@dataclass(frozen=True)
class Version:
    version: str
    date: str | None
    titre: str | None
    contenu: str


_cache: dict[str, object] = {"cle": None, "versions": []}


def trouver_fichier() -> Path | None:
    """Le premier CHANGELOG non vide trouvé (image, puis racine du dépôt)."""
    for chemin in EMPLACEMENTS:
        try:
            if chemin.is_file() and chemin.stat().st_size > 0:
                return chemin
        except OSError:
            continue
    return None


def decouper(texte: str) -> list[Version]:
    """Découpe un CHANGELOG en versions, dans l'ordre du fichier (le plus récent d'abord)."""
    versions: list[Version] = []
    courante: tuple[str, str | None, str | None] | None = None
    lignes: list[str] = []

    def clore() -> None:
        if courante is not None:
            # Le séparateur « --- » entre deux versions n'appartient à aucune.
            contenu = re.sub(r"\n*-{3,}\s*$", "", "\n".join(lignes).strip()).strip()
            versions.append(Version(courante[0], courante[1], courante[2], contenu))

    for ligne in texte.splitlines():
        if ligne.startswith("## "):
            clore()
            lignes = []
            m = _TITRE.match(ligne)
            courante = (m.group(1), m.group(2), m.group(3) or None) if m else None
            continue
        if courante is not None:
            lignes.append(ligne)
    clore()
    return versions


def charger() -> list[Version]:
    """Les versions du CHANGELOG, mises en cache tant que le fichier ne change pas."""
    chemin = trouver_fichier()
    if chemin is None:
        return []
    stat = chemin.stat()
    cle = (str(chemin), stat.st_mtime_ns, stat.st_size)
    if _cache["cle"] != cle:
        _cache["versions"] = decouper(chemin.read_text(encoding="utf-8", errors="replace"))
        _cache["cle"] = cle
    return list(_cache["versions"])  # type: ignore[arg-type]


def page(depart: int = 0, limite: int = 10) -> dict:
    """Une page de versions, du plus récent au plus ancien, et le total."""
    versions = charger()
    depart = max(0, depart)
    limite = max(1, min(limite, 50))
    return {
        "total": len(versions),
        "versions": [asdict(v) for v in versions[depart:depart + limite]],
    }
