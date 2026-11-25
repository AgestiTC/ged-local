"""
Courrier / mail — la demande mise en forme pour l'IA (25/11/2026)
================================================================
Écrire un courrier passait par « Rapport rédigé », qui exige des documents : le bouton restait sur
« Sélectionnez des documents ». La tuile « Courrier / mail » de Créer passe par le MÊME job durable
que le rapport (`rapport`, flux SSE, historique, exports), avec ses propres consignes du registre
(`courrier.systeme`, `courrier.consigne`, modifiables dans Paramètres › Prompts).

- L'expéditeur vient de « Vos coordonnées » (Paramètres) : saisi une fois, jamais retapé.
- Un champ vide n'est pas inventé : il devient un repère entre crochets que l'IA recopie.
- Le modèle « Auto » reste LOCAL même en mode IA GECO (`routers/generate._resoudre_courrier`) :
  un courrier contient presque toujours des données personnelles.

Fonctions PURES (hors lecture de la configuration) : testées sans IA.
"""
from __future__ import annotations

from services import prompts

GENRES = ("courrier", "mail")
TONS = {
    "formel": "formel et respectueux (vouvoiement)",
    "cordial": "cordial et chaleureux, tout en restant poli",
    "neutre": "neutre et factuel",
}

# La forme attendue, selon le genre : ce qui distingue une lettre d'un mail.
FORMES = {
    "courrier": (
        "une lettre complète, prête à imprimer : coordonnées de l'expéditeur en haut à gauche, "
        "destinataire, lieu et date ([date] si elle n'est pas donnée), objet, formule d'appel, "
        "corps en paragraphes, formule de politesse, nom de l'expéditeur en signature."
    ),
    "mail": (
        "un mail : une première ligne « Objet : … », puis la formule d'appel, des paragraphes "
        "courts, une formule de politesse brève et le nom de l'expéditeur. Pas d'adresse postale "
        "ni de date en en-tête."
    ),
}

#: Champs de « Vos coordonnées » (Paramètres), dans l'ordre d'un en-tête de lettre.
CHAMPS_PROFIL = ("profil_nom", "profil_adresse", "profil_code_postal", "profil_ville",
                 "profil_telephone", "profil_email")

A_PRECISER = "[à préciser]"


def _propre(valeur: str | None) -> str:
    return " ".join((valeur or "").split())


def expediteur(profil: dict[str, str | None]) -> str:
    """L'en-tête de l'expéditeur depuis « Vos coordonnées ». Rien de saisi → un repère, pas une invention."""
    nom = _propre(profil.get("profil_nom"))
    adresse = _propre(profil.get("profil_adresse"))
    ville = " ".join(x for x in (_propre(profil.get("profil_code_postal")), _propre(profil.get("profil_ville"))) if x)
    tel = _propre(profil.get("profil_telephone"))
    email = _propre(profil.get("profil_email"))
    lignes = [nom or "[nom de l'expéditeur]", adresse, ville,
              f"Tél. : {tel}" if tel else "", email]
    return "\n".join(x for x in lignes if x)


def lire_profil() -> dict[str, str | None]:
    """« Vos coordonnées » telles que réglées dans Paramètres (base > environnement)."""
    from services.runtime_config import effective
    return {cle: effective(cle) for cle in CHAMPS_PROFIL}


def consigne(genre: str, destinataire: str, objet: str, ton: str, demande: str,
             profil: dict[str, str | None]) -> str:
    """La demande complète envoyée à l'IA (gabarit `courrier.consigne` du registre)."""
    genre = genre if genre in GENRES else "courrier"
    return prompts.rendre(
        "courrier.consigne",
        forme=FORMES[genre],
        expediteur=expediteur(profil),
        destinataire=_propre(destinataire) or A_PRECISER,
        objet=_propre(objet) or A_PRECISER,
        ton=TONS.get(ton, TONS["formel"]),
        demande=(demande or "").strip(),
    )


def titre(genre: str, objet: str, destinataire: str) -> str:
    """Titre de l'historique : « Courrier — objet » (sinon le destinataire)."""
    libelle = "Mail" if genre == "mail" else "Courrier"
    sujet = _propre(objet) or (f"à {_propre(destinataire)}" if _propre(destinataire) else "sans objet")
    return f"{libelle} — {sujet}"[:120]
