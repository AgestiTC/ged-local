"""
Emploi à domicile — sérialisation des intervenants et entretiens (étape 14 bis : sorti de
`routers/emploi_domicile_visites.py`, plafond de 800 lignes). Fonctions pures vers des `dict` JSON :
aucune dépendance HTTP. L'identité administrative n'y sort qu'en aperçu masqué.
"""
from __future__ import annotations

from datetime import date

from models.emploi_domicile import Entretien, Intervenant
from services import crypto
from services.emploi_domicile import horaires as horaires_mod


def _serialiser_entretien(e: Entretien) -> dict:
    reponses = e.reponses or {}
    return {
        "id": str(e.id), "intervenant_id": str(e.intervenant_id),
        "rang": e.rang, "type": e.type, "statut": e.statut,
        "date_prevue": e.date_prevue.isoformat() if e.date_prevue else None,
        "heure_debut": e.heure_debut, "heure_fin": e.heure_fin, "lieu": e.lieu,
        "impression": e.impression, "note": e.note,
        "reponses": reponses,
        "nb_repondues": sum(1 for r in reponses.values() if r.get("avis") or r.get("texte")),
        "jalon_id": str(e.jalon_id) if e.jalon_id else None,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


def _apercu(chiffre: str | None, garde: int = 4) -> str | None:
    """
    Aperçu masqué d'une donnée chiffrée : `•••• 1234`, ou `None` si rien n'est enregistré.

    Les derniers caractères suffisent à **reconnaître** la bonne valeur (« c'est bien cet
    IBAN-là ») sans la divulguer. Rendre `True`/`False` obligerait à ouvrir le clair pour
    vérifier qu'on n'a pas saisi deux fois la même chose au mauvais endroit — soit exactement
    l'inverse de ce qu'on cherche.
    """
    if not chiffre:
        return None
    clair = crypto.decrypt(chiffre)
    if not clair:
        # Déchiffrement impossible (clé changée) : on ne prétend pas que le champ est vide,
        # sinon l'utilisateur le ressaisirait par-dessus sans jamais savoir ce qui a cassé.
        return "•••• (illisible)"
    fin = clair[-garde:] if len(clair) > garde else ""
    return f"•••• {fin}".strip()


def _serialiser_intervenant(i: Intervenant, nb_entretiens: int = 0,
                            prochain: Entretien | None = None) -> dict:
    return {
        "id": str(i.id), "dossier_id": str(i.dossier_id), "profil": i.profil,
        "nom": i.nom, "prenom": i.prenom, "telephone": i.telephone, "email": i.email,
        "commune": i.commune, "adresse": i.adresse,
        "agrement_numero": i.agrement_numero,
        "agrement_echeance": i.agrement_echeance.isoformat() if i.agrement_echeance else None,
        # Une échéance d'agrément dépassée doit sauter aux yeux : sans agrément valide, il n'y
        # a ni aide ni accueil légal — et c'est la date qu'on oublie de regarder.
        "agrement_perime": bool(i.agrement_echeance and i.agrement_echeance < date.today()),
        "photo": bool(i.photo), "photo_accord": i.photo_accord,
        # Identité administrative : APERÇU MASQUÉ uniquement. Le clair passe par une route
        # dédiée, un geste à la fois — un champ affiché par défaut finit dans une capture
        # d'écran, un partage de session ou une impression.
        "numero_secu": _apercu(i.numero_secu_chiffre, garde=4),
        "iban": _apercu(i.iban_chiffre, garde=4),
        "places": i.places, "tarif_annonce": i.tarif_annonce,
        "disponible_le": i.disponible_le.isoformat() if i.disponible_le else None,
        # Une disponibilité PASSÉE n'est plus une disponibilité : c'est une information
        # périmée qu'on lit encore comme une promesse. L'écran doit pouvoir le signaler
        # sans recalculer la date de son côté.
        "disponible_depasse": bool(i.disponible_le and i.disponible_le < date.today()),
        "disponibilite": i.disponibilite, "statut": i.statut, "note": i.note,
        "place_dispo": i.place_dispo,
        "place_libelle": horaires_mod.libelle_place(
            i.place_dispo, i.disponible_le.isoformat() if i.disponible_le else None),
        "horaires": i.horaires,
        "heures_semaine": horaires_mod.heures_par_semaine(i.horaires),
        "vacances_scolaires": i.vacances_scolaires,
        "nb_entretiens": nb_entretiens,
        "prochain_rdv": _serialiser_entretien(prochain) if prochain else None,
        "created_at": i.created_at.isoformat() if i.created_at else None,
    }
