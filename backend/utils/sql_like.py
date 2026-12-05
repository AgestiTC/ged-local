r"""
Motifs LIKE « commence par » — UNE seule définition (plan cohérence-structure, étape 15)
=======================================================================================
Un chemin contient très souvent `_` (`01_bebe`) ou `%` : dans un LIKE ils valent « n'importe quel(s)
caractère(s) », donc un préfixe non échappé déborde sur les dossiers voisins. Toujours passer par ici, et
toujours avec `escape` posé (`commence_par` le pose).

Sensible à la casse, donc servi par l'index `idx_documents_chemin_motif (chemin text_pattern_ops)` —
contrairement à `ilike`, qui ne l'utilise pas.
"""
from __future__ import annotations

ESCAPE = "\\"


def motif_like(prefixe: str | None) -> str:
    r"""Motif « commence par `prefixe` » : `\`, `%` et `_` du préfixe sont pris littéralement."""
    return (prefixe or "").replace("\\", r"\\").replace("%", r"\%").replace("_", r"\_") + "%"


def commence_par(colonne, prefixe: str | None):
    r"""Condition SQLAlchemy `colonne LIKE 'préfixe%' ESCAPE '\'`, préfixe échappé."""
    return colonne.like(motif_like(prefixe), escape=ESCAPE)
