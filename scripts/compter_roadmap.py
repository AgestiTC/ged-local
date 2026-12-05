#!/usr/bin/env python3
"""Compte les cases de roadmap dans un ou plusieurs fichiers Markdown (lecture seule).

Usage : python -I scripts/compter_roadmap.py [FICHIER.md ...]
Par défaut : ROADMAP.md et docs/roadmap-archive.md (s'ils existent), à la racine du dépôt.

Compte les lignes de cases `- [x]`, `- [~]`, `- [ ]` et `- [-]` (abandonné, indentation tolérée),
et affiche les totaux par fichier puis le total cumulé. Ne modifie rien.
"""
import re
import sys
from pathlib import Path

MOTIF = re.compile(r"^\s*[-*]\s\[([x ~-])\]", re.IGNORECASE)
RACINE = Path(__file__).resolve().parent.parent
DEFAUT = [RACINE / "ROADMAP.md", RACINE / "docs" / "roadmap-archive.md"]


def compter(chemin: Path) -> dict[str, int]:
    totaux = {"x": 0, "~": 0, " ": 0, "-": 0}
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        m = MOTIF.match(ligne)
        if m:
            cle = m.group(1).lower()
            totaux[cle] += 1
    return totaux


def main(args: list[str]) -> int:
    fichiers = [Path(a) for a in args] if args else [f for f in DEFAUT if f.exists()]
    if not fichiers:
        print("Aucun fichier à compter.", file=sys.stderr)
        return 1
    cumul = {"x": 0, "~": 0, " ": 0, "-": 0}
    for f in fichiers:
        if not f.exists():
            print(f"absent : {f}", file=sys.stderr)
            return 1
        t = compter(f)
        for k in cumul:
            cumul[k] += t[k]
        print(f"{f.name}: [x]={t['x']} [~]={t['~']} [ ]={t[' ']} [-]={t['-']}")
    print(f"TOTAL: [x]={cumul['x']} [~]={cumul['~']} [ ]={cumul[' ']} [-]={cumul['-']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
