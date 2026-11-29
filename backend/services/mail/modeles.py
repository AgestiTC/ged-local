"""
Modèles de mail — plan mails, étape 16 (29/11/2026)
===================================================
Décision du cahier des charges (§ 3.3) : « oui, modèles simples ». Le mail part en texte brut : les
marqueurs d'image (`[[MAIL_LOGO_ENTETE]]` de l'appli d'origine) n'ont pas de sens ici, on garde ceux qui
se remplissent d'un mot.

- **Modèles par défaut** (`DEFAUTS`, au code) : chacun peut les retoucher ; sa version retouchée est une
  ligne `mail_modeles` portant `cle_defaut`. ↺ « revenir au défaut » = supprimer cette ligne.
- **Modèles à soi** : ligne sans `cle_defaut`.
- **Marqueurs** (`MARQUEURS`) : remplis à l'insertion dans la fenêtre de rédaction. Un marqueur inconnu
  est REFUSÉ à l'enregistrement — sinon il partirait tel quel chez le destinataire.

Tout est PUR ici ; les routes sont dans `routers/mail_modeles.py`.
"""
from __future__ import annotations

import re

NOM_MAX = 100
OBJET_MAX = 300
TEXTE_MAX = 20_000
MODELES_MAX = 50            # modèles à soi par personne

MARQUEURS: dict[str, str] = {
    "PRENOM": "votre prénom",
    "NOM": "votre nom complet",
    "DATE": "la date du jour",
    "EXPEDITEUR": "le nom de la personne à qui vous répondez",
    "OBJET": "l'objet du mail d'origine",
}

DEFAUTS: dict[str, dict[str, str]] = {
    "accuse_reception": {
        "nom": "Accusé de réception",
        "objet": "",
        "texte": "Bonjour [[EXPEDITEUR]],\n\nJ'ai bien reçu votre message et je reviens vers vous rapidement.\n\n"
                 "Bonne journée,",
    },
    "demande_document": {
        "nom": "Demande d'un document",
        "objet": "Demande de document",
        "texte": "Bonjour,\n\nPourriez-vous m'envoyer le document suivant : \n\nJe vous en remercie par avance.\n\n"
                 "Cordialement,",
    },
    "relance": {
        "nom": "Relance",
        "objet": "Relance",
        "texte": "Bonjour,\n\nJe me permets de revenir vers vous au sujet de mon message précédent, resté "
                 "sans réponse à ce jour ([[DATE]]).\n\nPourriez-vous me tenir informé ?\n\nCordialement,",
    },
    "remerciement": {
        "nom": "Remerciement",
        "objet": "",
        "texte": "Bonjour [[EXPEDITEUR]],\n\nMerci beaucoup pour votre retour.\n\nBien cordialement,",
    },
}

_MARQUEUR = re.compile(r"\[\[([^\[\]]*)\]\]")


class ErreurModele(Exception):
    """Motif lisible, affiché tel quel."""


def marqueurs_inconnus(*textes: str | None) -> list[str]:
    """Les `[[X]]` qui ne sont pas des marqueurs connus, dans l'ordre, sans doublon. PURE."""
    vus: list[str] = []
    for t in textes:
        for m in _MARQUEUR.findall(t or ""):
            if m not in MARQUEURS and m not in vus:
                vus.append(m)
    return vus


def valider(nom: str | None, objet: str | None, texte: str | None) -> dict:
    """Le modèle saisi, nettoyé : {nom, objet, texte}. Lève `ErreurModele` avec le motif. PURE."""
    n = " ".join((nom or "").split())
    o = " ".join((objet or "").split())
    t = (texte or "").replace("\r\n", "\n").strip()
    if not n:
        raise ErreurModele("Donnez un nom au modèle.")
    if len(n) > NOM_MAX:
        raise ErreurModele(f"Nom trop long : au plus {NOM_MAX} caractères.")
    if len(o) > OBJET_MAX:
        raise ErreurModele(f"Objet trop long : au plus {OBJET_MAX} caractères.")
    if not t:
        raise ErreurModele("Le texte du modèle est vide.")
    if len(t) > TEXTE_MAX:
        raise ErreurModele("Le texte du modèle est trop long.")
    inconnus = marqueurs_inconnus(o, t)
    if inconnus:
        connus = ", ".join(f"[[{k}]]" for k in MARQUEURS)
        raise ErreurModele(f"Marqueur inconnu : [[{inconnus[0]}]]. Marqueurs possibles : {connus}.")
    return {"nom": n, "objet": o, "texte": t}


def liste(lignes: list) -> list[dict]:
    """Les modèles d'une personne : les défauts d'abord (retouchés ou non, dans l'ordre du code), puis les
    siens par nom. `lignes` = ses `MailModele`. PURE."""
    retouches = {l.cle_defaut: l for l in lignes if l.cle_defaut}
    sortie = []
    for cle, d in DEFAUTS.items():
        l = retouches.get(cle)
        sortie.append({
            "id": f"defaut:{cle}", "cle_defaut": cle, "a_moi": False, "modifie": l is not None,
            "nom": l.nom if l else d["nom"], "objet": (l.objet if l else d["objet"]) or "",
            "texte": l.texte if l else d["texte"], "defaut": d,
        })
    a_moi = sorted((l for l in lignes if not l.cle_defaut), key=lambda l: (l.nom or "").casefold())
    for l in a_moi:
        sortie.append({"id": str(l.id), "cle_defaut": None, "a_moi": True, "modifie": False,
                       "nom": l.nom, "objet": l.objet or "", "texte": l.texte, "defaut": None})
    return sortie
