"""
Extraction — nettoyage du texte rendu par Tika (étape 14 bis : découpé de `extraction.py`)
=========================================================================================
Fonctions pures : retrait des caractères refusés par PostgreSQL, lecture de la clé du contenu de `/rmeta`
(selon la version de Tika), plafond de longueur.
"""

import re

from logger import get_logger

log = get_logger(__name__)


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
