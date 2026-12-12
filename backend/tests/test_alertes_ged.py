"""
GED → cloche : « nouveaux documents » et « échec d'indexation » (`services/alertes_ged.py`, 12/12/2026).

Critères d'acceptation :
  - un RÉSUMÉ par type et par jour (regroupé par dossier, et par cause pour les erreurs), jamais un
    message par document ;
  - tant qu'il n'est pas lu, il est mis à jour (pas de seconde notification) ;
  - lu, le suivant ne compte que ce qui est arrivé depuis ;
  - ce qui arrive entre la dernière passe de la veille et minuit n'est pas perdu ;
  - les copies (doublon_de) ne comptent pas ; l'alerte coupée dans les préférences n'écrit rien.
Données fictives, aucun appel réseau.
"""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from models.document import Document
from models.notification import POSTE_LOCAL, Notification, NotificationPreference
from services import alertes_ged as ag
from utils.fuseau import maintenant_local

NAS = "smb://192.168.42.200"
NUL = "Fichier vide : il ne contient que des zéros (100 octets)."
DELAI = "RetryError[… raised ReadTimeout>]"


def _jour() -> date:
    return maintenant_local().date()


def _a(jour: date, heures: float) -> datetime:
    """Un instant du jour (heure locale), en UTC naïf comme le stocke SQLite."""
    return (ag._debut_du_jour(jour) + timedelta(hours=heures)).replace(tzinfo=None)


def _doc(chemin: str, quand: datetime, statut: str = "enriched", erreur: str | None = None, **kw) -> Document:
    nom = chemin.rsplit("/", 1)[-1]
    return Document(nom=nom, chemin=chemin, extension=nom.rsplit(".", 1)[-1], hash_sha256=uuid.uuid4().hex,
                    statut=statut, erreur=erreur, taille_octets=100, created_at=quand, updated_at=quand, **kw)


async def _notifs(db, type_: str) -> list[Notification]:
    return list((await db.execute(select(Notification).where(Notification.type == type_)
                                  .order_by(Notification.created_at))).scalars().all())


# --------------------------------------------------------------------------- #
# Résumés (PURS)                                                               #
# --------------------------------------------------------------------------- #
class TestResumes:
    def test_rien_de_nouveau_pas_de_resume(self):
        assert ag.resume_nouveaux(0, []) is None
        assert ag.resume_echecs([]) is None

    def test_singulier_et_pluriel(self):
        assert ag.resume_nouveaux(1, [f"{NAS}/home/Tom/a.pdf"]).titre == "📄 1 nouveau document dans la GED"
        assert ag.resume_nouveaux(2, []).titre == "📄 2 nouveaux documents dans la GED"
        assert ag.resume_echecs([(f"{NAS}/home/Tom/a.pdf", NUL)]).titre == "⚠️ 1 document en échec d'indexation"

    def test_regroupe_par_dossier_les_plus_gros_d_abord(self):
        chemins = ([f"{NAS}/home/Tom/a{i}.pdf" for i in range(3)] + [f"{NAS}/media/Films/x.mkv"]
                   + [f"{NAS}/photo/2024/p.jpg", f"{NAS}/music/m.mp3", f"{NAS}/docker/d.txt"])
        r = ag.resume_nouveaux(len(chemins), chemins)
        assert r.contenu.startswith("Arrivés dans : home/Tom (3), ")
        assert r.contenu.endswith(", +2 dossiers.")

    def test_echecs_par_cause_avec_le_chemin_vers_l_ecran(self):
        r = ag.resume_echecs([(f"{NAS}/home/Tom/a.pdf", NUL), (f"{NAS}/home/Tom/b.pdf", NUL),
                              (f"{NAS}/photo/c.jpg", DELAI)])
        assert r.titre == "⚠️ 3 documents en échec d'indexation"
        assert r.contenu.startswith("Fichier rempli de zéros (2) · Délai dépassé (1). Dans : home/Tom (2), photo (1).")
        assert "Paramètres › Maintenance › Documents en erreur" in r.contenu


# --------------------------------------------------------------------------- #
# Passes horaires                                                              #
# --------------------------------------------------------------------------- #
async def test_un_resume_par_type_mis_a_jour_tant_qu_il_n_est_pas_lu(db_session):
    jour = _jour()
    original = _doc(f"{NAS}/home/Tom/facture.pdf", _a(jour, 1))
    db_session.add(original)
    await db_session.flush()
    db_session.add_all([
        _doc(f"{NAS}/home/Tom/releve.pdf", _a(jour, 1)),
        _doc(f"{NAS}/home/Tom/copie.pdf", _a(jour, 1), doublon_de=original.id),     # copie : ne compte pas
        _doc(f"{NAS}/home/Tom/vide.pdf", _a(jour, 1), statut="error", erreur=NUL),
        _doc(f"{NAS}/home/Tom/ancien.pdf", _a(jour, -30)),                          # avant-hier : hors résumé
    ])
    await db_session.commit()

    assert await ag.signaler(db_session, jour) == 2
    [n] = await _notifs(db_session, ag.TYPE_NOUVEAUX)
    assert n.titre == "📄 3 nouveaux documents dans la GED" and "home/Tom (3)" in n.contenu
    assert n.lien == "/ged" and n.pour_role == "admin" and n.cle == f"ged-nouveaux:{jour.isoformat()}"
    [e] = await _notifs(db_session, ag.TYPE_ECHECS)
    assert e.titre == "⚠️ 1 document en échec d'indexation" and e.lien == "/settings?section=set-maintenance"

    # Une heure plus tard, un document de plus : la MÊME notification est mise à jour.
    db_session.add(_doc(f"{NAS}/photo/2024/p.jpg", _a(jour, 2)))
    await db_session.commit()
    await ag.signaler(db_session, jour)
    [n] = await _notifs(db_session, ag.TYPE_NOUVEAUX)
    assert n.titre == "📄 4 nouveaux documents dans la GED"


async def test_lue_la_suivante_ne_compte_que_ce_qui_est_arrive_depuis(db_session):
    jour = _jour()
    db_session.add(_doc(f"{NAS}/home/Tom/a.pdf", _a(jour, 1)))
    await db_session.commit()
    await ag.signaler(db_session, jour)
    [n] = await _notifs(db_session, ag.TYPE_NOUVEAUX)
    n.lu, n.created_at = True, _a(jour, 2)          # lue ; sa dernière mise à jour était à 2 h
    await db_session.commit()

    assert await ag.signaler(db_session, jour) == 0                     # rien de neuf : rien d'écrit
    db_session.add(_doc(f"{NAS}/media/Films/Dune (2021)/dune.mkv", _a(jour, 3)))
    await db_session.commit()
    assert await ag.signaler(db_session, jour) == 1
    nouvelle, lue = sorted(await _notifs(db_session, ag.TYPE_NOUVEAUX), key=lambda n: n.lu)   # pas par date : avant 2 h, 2 h est à venir
    assert lue.lu and not nouvelle.lu
    assert nouvelle.titre == "📄 1 nouveau document dans la GED" and "media/Films (1)" in nouvelle.contenu


async def test_ce_qui_arrive_avant_minuit_n_est_pas_perdu(db_session):
    jour = _jour()
    veille = jour - timedelta(days=1)
    db_session.add(Notification(type=ag.TYPE_NOUVEAUX, cle=f"ged-nouveaux:{veille.isoformat()}",
                                titre="t", contenu="c", created_at=_a(jour, -1)))   # dernière passe : 23 h
    db_session.add_all([_doc(f"{NAS}/home/Tom/tard.pdf", _a(jour, -0.5)),          # 23 h 30, la veille
                        _doc(f"{NAS}/home/Tom/deja.pdf", _a(jour, -2))])           # déjà dans celle de la veille
    await db_session.commit()

    await ag.signaler(db_session, jour)
    n = (await _notifs(db_session, ag.TYPE_NOUVEAUX))[-1]
    assert n.cle == f"ged-nouveaux:{jour.isoformat()}" and n.titre == "📄 1 nouveau document dans la GED"


async def test_une_erreur_ancienne_n_est_pas_resignalee(db_session):
    jour = _jour()
    db_session.add(_doc(f"{NAS}/home/Tom/vieux.pdf", _a(jour, -48), statut="error", erreur=NUL))
    await db_session.commit()
    assert await ag.signaler(db_session, jour) == 0


@pytest.mark.parametrize("coupee", [ag.TYPE_NOUVEAUX, ag.TYPE_ECHECS])
async def test_une_alerte_coupee_n_ecrit_rien(db_session, coupee):
    jour = _jour()
    db_session.add(NotificationPreference(utilisateur_id=POSTE_LOCAL, alertes={coupee: False},
                                          seuil_disque_pct=80, seuil_croissance_pct=50, seuil_croissance_gio=5))
    db_session.add_all([_doc(f"{NAS}/home/Tom/a.pdf", _a(jour, 1)),
                        _doc(f"{NAS}/home/Tom/b.pdf", _a(jour, 1), statut="error", erreur=NUL)])
    await db_session.commit()

    assert await ag.signaler(db_session, jour) == 1
    assert await _notifs(db_session, coupee) == []


def test_les_deux_alertes_sont_reglables_et_reservees_aux_admins():
    from services import notifier
    for t in (ag.TYPE_NOUVEAUX, ag.TYPE_ECHECS):
        assert notifier.TYPES[t]["admin"] is True and notifier.TYPES[t]["defaut"] is True


def test_minuit_est_celui_du_foyer():
    jour = date(2026, 7, 1)                         # heure d'été à Paris : minuit = 22 h UTC la veille
    assert ag._debut_du_jour(jour) == datetime(2026, 6, 30, 22, 0, tzinfo=timezone.utc)
