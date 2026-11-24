"""
Notification de fin de lot (24/11/2026, demande de Thomas) : dire QUOI, D'OÙ et VERS OÙ, sans en faire
un rapport — c'est une notification. Fonctions pures, données fictives.
"""

from services.rangement import alertes


def _op(source: str, dossier: str, taille: int = 10, **kw) -> dict:
    return {"proposition_id": 1, "source": source, "dossier": dossier, "nom": source.rsplit("/", 1)[-1],
            "renomme": False, "est_dossier": False, "taille": taille, **kw}


def test_resume_d_un_seul_dossier_et_de_plusieurs():
    assert alertes.resume_dossiers(["Series/NCIS/S01", "Series/NCIS/S01"]) == "`Series/NCIS/S01`"
    assert alertes.resume_dossiers([f"Series/NCIS/S{n:02d}" for n in range(1, 22)]) == \
        "`Series/NCIS` : S01, S02, S03… (21 dossiers)"
    assert alertes.resume_dossiers(["Films", "Series/Dark"]) == "Films, Series (2 dossiers)"   # rien en commun
    assert alertes.resume_dossiers([""]) == "`racine`"
    assert alertes.resume_dossiers([]) == ""


def test_resume_d_un_lot_depuis_et_vers():
    ops = [_op(f"Series/NCIS/NCIS/NCIS.S{n:02d}/NCIS.S{n:02d}E01.mkv", f"Series/NCIS/S{n:02d}") for n in range(1, 4)]
    r = alertes.resume_lot(ops)
    assert r == {"depuis": "`Series/NCIS/NCIS` : NCIS.S01, NCIS.S02, NCIS.S03 (3 dossiers)",
                 "vers": "`Series/NCIS` : S01, S02, S03 (3 dossiers)"}
    # Une annulation fait le chemin inverse.
    assert alertes.resume_lot(ops, annulation=True) == {"depuis": r["vers"], "vers": r["depuis"]}
    # Des renommages sur place : un seul lieu.
    ren = [_op("Series/Dark/S01/a.mkv", "Series/Dark/S01", renommage=True)]
    assert alertes.resume_lot(ren) == {"dans": "`Series/Dark/S01`"}
    assert alertes.resume_lot([]) == {}


def test_la_notification_dit_quoi_d_ou_et_vers_ou():
    r = {"statut": "range", "message": "487 déplacé(s) — 20 dossier(s) vidé(s) retiré(s)",
         "lot": "Lot du 24/11/2026 17:02", "emplacement": "Médiathèque", "octets": 725_000_000_000,
         "depuis": "`Series/NCIS/NCIS` : NCIS.S01… (21 dossiers)", "vers": "`Series/NCIS` : S01… (21 dossiers)"}
    ev = alertes.evenement_tache("rangement_appliquer", "j", "completed", r, None)
    assert ev.titre == "✅ Rangement d'un lot : rangé"
    lignes = ev.contenu.split("\n")
    assert lignes[0] == "**Lot du 24/11/2026 17:02** (Médiathèque) : rangé."
    assert "487 déplacé(s) — 20 dossier(s) vidé(s) retiré(s) · 675,2 Go" in ev.contenu
    assert "- **Depuis** : `Series/NCIS/NCIS` : NCIS.S01… (21 dossiers)" in lignes
    assert "- **Vers** : `Series/NCIS` : S01… (21 dossiers)" in lignes
    assert len(lignes) <= 6                                            # une notification, pas un rapport


def test_sans_resume_la_notification_reste_comme_avant():
    ev = alertes.evenement_tache("rangement_appliquer", "j", "completed", {"statut": "range", "message": "3 éléments"}, None)
    assert ev.contenu == "**Rangement d'un lot** : rangé.\n\n3 éléments"
