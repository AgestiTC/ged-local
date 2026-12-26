"""
Mise en forme d'une page selon le « Modèle de tuto » du wiki (BookStack, page 123, livre 122).

Conventions reprises de la page modèle (commentaire « CONVENTIONS DE STYLE — Wiki Agesti ») :
un seul titre H1 en tête ; un encart « > **Prérequis** » ; des sections H2 numérotées
« ## 1. », « ## 2. »… séparées par « --- » ; une langue sur chaque bloc de code ; des encarts
normalisés 💡 Astuce · ⚠️ Attention · 🔒 Sécurité · ℹ️ Info ; une section finale « Bonnes
pratiques / Maintenance », non numérotée.

Ce module ne fait QUE de la forme, sans IA ni appel réseau : il ne rédige rien, il n'invente
aucun prérequis. Le fond (intro, prérequis, bonnes pratiques) vient de la rédaction, guidée par
la consigne `wiki.tuto` (services/prompts.py). Deux garanties :
- rien n'est modifié à l'intérieur d'un bloc de code ni d'un commentaire HTML ;
- la mise en forme est IDEMPOTENTE : la repasser sur une page déjà mise en forme ne change rien
  (une page republiée garde la même forme).
"""
from __future__ import annotations

import re

# Encarts normalisés du modèle : mot-clé (minuscules) → (emoji, libellé).
_ENCARTS: dict[str, tuple[str, str]] = {
    "astuce": ("💡", "Astuce"), "conseil": ("💡", "Astuce"), "tip": ("💡", "Astuce"),
    "attention": ("⚠️", "Attention"), "avertissement": ("⚠️", "Attention"),
    "warning": ("⚠️", "Attention"), "important": ("⚠️", "Attention"), "caution": ("⚠️", "Attention"),
    "sécurité": ("🔒", "Sécurité"), "securite": ("🔒", "Sécurité"), "security": ("🔒", "Sécurité"),
    "info": ("ℹ️", "Info"), "information": ("ℹ️", "Info"), "note": ("ℹ️", "Info"),
}
# Alertes à la GitHub (`> [!NOTE]`) : même normalisation.
_ALERTES_GITHUB = {"note": "info", "tip": "astuce", "important": "important",
                   "warning": "warning", "caution": "caution"}

# Sections H2 qui ne sont pas des étapes : jamais numérotées (le modèle finit par
# « ## Bonnes pratiques / Maintenance », sans numéro).
_NON_NUMEROTEES = ("bonnes pratiques", "maintenance", "sources", "annexe", "références",
                   "references", "conclusion", "pour aller plus loin", "voir aussi", "glossaire",
                   "résumé", "en résumé", "faq")

_PREREQUIS = re.compile(r"^pr[ée][- ]?requis\b", re.IGNORECASE)
_TITRE = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
_CLOTURE = re.compile(r"^([ \t]*)(`{3,}|~{3,})[ \t]*(\S*)")
# Numéro déjà présent (« 2. », « 3) », « Étape 4 : ») : retiré puis remis dans l'ordre.
_NUMERO = re.compile(r"^(?:(?:[ée]tape|step)[ \t]*\d+[ \t]*[:.)—–-]?|\d+[ \t]*[.)])[ \t]*", re.IGNORECASE)
_EMOJIS = "💡⚠🔒ℹ❗📝✅🚨\ufe0f"
# « > **Note** : texte », « > Astuce — texte », « > 💡 **Astuce** — texte » (forme déjà normale).
_ENCART = re.compile(
    r"^>[ \t]*(?:[" + _EMOJIS + r"][ \t]*)*(\*\*)?[ \t]*([A-Za-zÀ-ÿ]+)[ \t]*(\*\*)?"
    r"[ \t]*(?:[:：—–-][ \t]*)?(?:\*\*)?[ \t]*(.*)$"
)
_ALERTE = re.compile(r"^>[ \t]*\[!(\w+)\][ \t]*(.*)$", re.IGNORECASE)
_SEPARATEURS = (":", "：", "—", "–", "-")


def _est_non_numerotee(texte: str) -> bool:
    t = texte.strip().lower()
    return any(t.startswith(m) for m in _NON_NUMEROTEES)


def _encart(ligne: str) -> str:
    """Normalise la 1ʳᵉ ligne d'un encart connu ; toute autre citation est rendue telle quelle."""
    alerte = _ALERTE.match(ligne)
    if alerte and alerte.group(1).lower() in _ALERTES_GITHUB:
        emoji, libelle = _ENCARTS[_ALERTES_GITHUB[alerte.group(1).lower()]]
        reste = alerte.group(2).strip()
        return f"> {emoji} **{libelle}**" + (f" — {reste}" if reste else "")
    m = _ENCART.match(ligne)
    if not m or m.group(2).lower() not in _ENCARTS:
        return ligne
    gras_ouvert, mot, gras_ferme, reste = m.groups()
    # Le mot doit être clairement un intitulé (en gras, ou suivi d'un séparateur, ou seul) :
    # « > Note de frais à rendre » reste une citation ordinaire.
    apres = ligne[m.end(2):].lstrip(" \t*")
    if not gras_ouvert and not (apres[:1] in _SEPARATEURS or not apres):
        return ligne
    if gras_ouvert and not gras_ferme and apres[:1] not in _SEPARATEURS:
        return ligne
    emoji, libelle = _ENCARTS[mot.lower()]
    reste = reste.strip()
    return f"> {emoji} **{libelle}**" + (f" — {reste}" if reste else "")


def _blocs_proteges(lignes: list[str]) -> list[bool]:
    """Vrai pour chaque ligne située DANS un bloc de code (clôture de fin comprise) ou un
    commentaire HTML : ces lignes sont recopiées telles quelles. L'ouverture d'un bloc ne l'est
    pas (elle reçoit une langue si elle n'en a pas)."""
    protege = [False] * len(lignes)
    cloture: str | None = None
    commentaire = False
    for i, ligne in enumerate(lignes):
        if cloture is not None:
            protege[i] = True
            m = _CLOTURE.match(ligne)
            if m and m.group(2)[0] == cloture[0] and len(m.group(2)) >= len(cloture) and not m.group(3):
                cloture = None
            continue
        if commentaire:
            protege[i] = True
            commentaire = "-->" not in ligne
            continue
        m = _CLOTURE.match(ligne)
        if m:
            cloture = m.group(2)
            continue
        if ligne.lstrip().startswith("<!--"):
            protege[i] = True
            commentaire = "-->" not in ligne
    return protege


def _ajouter(sortie: list[str], ligne: str) -> None:
    """Ajoute une ligne en gardant au plus UNE ligne vide d'affilée."""
    if ligne == "" and (not sortie or sortie[-1] == ""):
        return
    sortie.append(ligne)


def _separateur(sortie: list[str]) -> None:
    """« --- » entouré de lignes vides (collé sous un texte, il en ferait un titre). Pas de
    séparateur juste sous le titre H1, ni deux à la suite."""
    while sortie and sortie[-1] == "":
        sortie.pop()
    if not sortie or sortie[-1] == "---" or sortie[-1].startswith("# "):
        _ajouter(sortie, "")
        return
    sortie.extend(["", "---", ""])


def mettre_en_forme(markdown: str, titre: str | None = None) -> str:
    """Le Markdown mis en forme selon le Modèle de tuto. `titre` sert de H1 s'il n'y en a pas en tête."""
    lignes = (markdown or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    protege = _blocs_proteges(lignes)
    sortie: list[str] = []

    # Titre : un seul H1, en tête. Le H1 placé en tête est gardé ; sinon le titre de la page.
    premiere = next((i for i, l in enumerate(lignes) if l.strip()), None)
    h1_en_tete = premiere is not None and not protege[premiere] and lignes[premiere].startswith("# ")
    if not h1_en_tete and titre and titre.strip():
        sortie.extend([f"# {titre.strip()}", ""])

    numero = 0
    prerequis = False                     # dans l'encart « Prérequis » en cours
    h1_a_garder = h1_en_tete or not (titre and titre.strip())
    for i, ligne in enumerate(lignes):
        if protege[i]:
            sortie.append(ligne)
            continue
        cl = _CLOTURE.match(ligne)
        if cl:
            prerequis = False
            # Ouverture de bloc sans langue → « text » (modèle : toujours une langue).
            sortie.append(ligne if cl.group(3) else f"{cl.group(1)}{cl.group(2)}text")
            continue
        t = _TITRE.match(ligne)
        if t:
            niveau, texte = len(t.group(1)), t.group(2).strip()
            prerequis = False
            if niveau == 1:
                if h1_a_garder:
                    h1_a_garder = False
                    _ajouter(sortie, f"# {texte}")
                    sortie.append("")
                    continue
                niveau = 2   # H1 supplémentaire → section
            if _PREREQUIS.match(_NUMERO.sub("", texte)):
                # Section « Prérequis » (tout niveau) → encart du modèle ; son contenu suit, cité.
                prerequis = True
                _ajouter(sortie, "")
                sortie.append("> **Prérequis**")
                continue
            if niveau == 2:
                texte = _NUMERO.sub("", texte)
                if not _est_non_numerotee(texte):
                    numero += 1
                    texte = f"{numero}. {texte}"
                _separateur(sortie)
                sortie.extend([f"## {texte}", ""])
                continue
            _ajouter(sortie, f"{'#' * niveau} {texte}")
            continue
        brut = ligne.strip()
        if prerequis:
            if not brut:
                continue          # pas de ligne vide au milieu de l'encart
            if brut != "---":
                contenu = brut[1:].strip() if brut.startswith(">") else ligne.rstrip()
                if contenu != "**Prérequis**":
                    sortie.append(f"> {contenu}".rstrip())
                continue
            prerequis = False     # « --- » : l'encart est fini, le séparateur suit
        if brut == "---":
            _separateur(sortie)
            continue
        if brut == "> **Prérequis**":
            # Encart déjà en forme (page republiée) : suivi, pour ne pas le casser.
            _ajouter(sortie, "")
            sortie.append(brut)
            prerequis = True
            continue
        if ligne.startswith(">"):
            sortie.append(_encart(ligne.rstrip()))
            continue
        _ajouter(sortie, ligne.rstrip())

    while sortie and sortie[-1] in ("", "---"):
        sortie.pop()
    return "\n".join(sortie) + "\n"
