"""
Veille, notification des abonnés (plan-veille-thematique, étape 3). Données fictives, transport simulé.

Acceptation : seuls les abonnés sont prévenus, une seule fois par relevé et par veille.
"""
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select, update

from models.acces import AccesModuleFerme
from models.auth import Utilisateur
from models.dossier import DossierThematique
from models.flux_rss import FluxRss, VeilleAbonnement
from models.notification import Notification, NotificationPreference
from services import modules_acces, notifier, rss_service, runtime_config, veille_auto, veille_notifications

MAINTENANT = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
MIDI = datetime(2026, 12, 26, 12, tzinfo=ZoneInfo("Europe/Paris"))   # hors des heures de silence


def _flux(*guids: str) -> bytes:
    items = "".join(f"<item><title>Article {g}</title><link>https://exemple.test/{g}</link><guid>{g}</guid></item>"
                    for g in guids)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>Fictif</title>{items}</channel></rss>'.encode()


def _transport(*guids: str) -> httpx.MockTransport:
    return httpx.MockTransport(lambda req: httpx.Response(200, content=_flux(*guids)))


@pytest.fixture(autouse=True)
def releve_allume(monkeypatch):
    monkeypatch.setattr(runtime_config, "_overrides", dict(runtime_config._overrides))
    runtime_config._overrides["veille_auto_active"] = "true"
    runtime_config._overrides["veille_auto_heures"] = "6"


async def _personne(db, nom, role="utilisateur") -> Utilisateur:
    u = Utilisateur(emetteur="test", sub=str(uuid.uuid4()), nom=nom, role=role)
    db.add(u)
    await db.flush()
    return u


async def _veille(db, *abonnes) -> DossierThematique:
    d = DossierThematique(titre="Veille informatique", slug=f"veille-{uuid.uuid4().hex[:8]}", releve_auto=True)
    db.add(d)
    await db.flush()
    db.add(FluxRss(dossier_id=d.id, url=f"https://93.184.216.34/{d.slug}.xml"))
    for u in abonnes:
        db.add(VeilleAbonnement(utilisateur_id=u.id, dossier_id=d.id))
    await db.commit()
    return d


async def _notifs(db, u) -> list[Notification]:
    return list((await db.execute(select(Notification).where(
        Notification.utilisateur_id == u.id, Notification.type == "veille_nouveautes"))).scalars().all())


async def _relever(db, d, *guids, quand=MAINTENANT):
    # Remet le dossier « dû » (UPDATE explicite : l'objet est expiré après commit, une affectation n'écrirait rien).
    await db.execute(update(DossierThematique).where(DossierThematique.id == d.id).values(veille_auto_le=None))
    await db.commit()
    return await veille_auto.passe(db, quand, _transport=_transport(*guids), maintenant_local=MIDI)


# ─── Qui est prévenu ───────────────────────────────────────────────────────────

async def test_seuls_les_abonnes_sont_prevenus(db_session):
    thomas, mlb, autre = (await _personne(db_session, "Thomas"), await _personne(db_session, "MLB"),
                          await _personne(db_session, "Autre"))
    d = await _veille(db_session, thomas, mlb)

    releves = await _relever(db_session, d, "a", "b", "c")
    assert releves[0]["nouveaux"] == 3 and releves[0]["prevenus"] == 2

    for u in (thomas, mlb):
        (n,) = await _notifs(db_session, u)
        assert n.titre == "Veille « Veille informatique » : 3 nouveaux articles"
        assert n.contenu == "3 articles à lire dans cette veille."
        assert n.lien == f"/dossiers?onglet=ma-veille&veille={d.slug}" and n.pour_role is None
    assert await _notifs(db_session, autre) == []


async def test_une_seule_notification_par_veille_remplacee_tant_qu_elle_n_est_pas_lue(db_session):
    thomas = await _personne(db_session, "Thomas")
    d = await _veille(db_session, thomas)
    await _relever(db_session, d, "a", "b")
    await _relever(db_session, d, "a", "b", "c")          # un seul nouveau
    (n,) = await _notifs(db_session, thomas)
    assert n.titre == "Veille « Veille informatique » : 1 nouvel article"
    assert n.contenu == "3 articles à lire dans cette veille."


async def test_releve_sans_nouveaute_rien(db_session):
    thomas = await _personne(db_session, "Thomas")
    d = await _veille(db_session, thomas)
    await _relever(db_session, d, "a")
    n = (await _notifs(db_session, thomas))[0]
    n.lu = True
    await db_session.commit()
    releves = await _relever(db_session, d, "a")           # rien de neuf
    assert releves[0]["nouveaux"] == 0 and releves[0]["prevenus"] == 0
    assert len(await _notifs(db_session, thomas)) == 1


# ─── Ce que la personne a choisi ───────────────────────────────────────────────

async def test_type_coupe_dans_les_preferences_rien(db_session):
    thomas = await _personne(db_session, "Thomas")
    db_session.add(NotificationPreference(utilisateur_id=thomas.id, alertes={"veille_nouveautes": False},
                                          seuil_disque_pct=80, seuil_croissance_pct=50, seuil_croissance_gio=5))
    d = await _veille(db_session, thomas)
    await _relever(db_session, d, "a")
    assert await _notifs(db_session, thomas) == []


async def test_menu_dossiers_ferme_ou_personne_bloquee_rien(db_session):
    ferme, bloque = await _personne(db_session, "Fermé"), await _personne(db_session, "Bloqué")
    bloque.bloque = True
    db_session.add(AccesModuleFerme(utilisateur_id=ferme.id, module="dossiers"))
    d = await _veille(db_session, ferme, bloque)
    releves = await _relever(db_session, d, "a")
    assert releves[0]["prevenus"] == 0
    assert await _notifs(db_session, ferme) == [] and await _notifs(db_session, bloque) == []


async def test_heures_de_silence_notification_masquee_jusqu_a_leur_fin(db_session):
    thomas = await _personne(db_session, "Thomas")
    db_session.add(NotificationPreference(utilisateur_id=thomas.id, alertes={}, seuil_disque_pct=80,
                                          seuil_croissance_pct=50, seuil_croissance_gio=5,
                                          silence_debut="11:00", silence_fin="14:00"))
    d = await _veille(db_session, thomas)
    await _relever(db_session, d, "a")
    (n,) = await _notifs(db_session, thomas)
    assert n.visible_le is not None


# ─── Le relevé manuel ne prévient pas ; la cloche suit le menu fermé ───────────

async def test_releve_manuel_ne_previent_pas(db_session):
    thomas = await _personne(db_session, "Thomas")
    d = await _veille(db_session, thomas)
    recap = await rss_service.rafraichir_dossier(db_session, d.id, _transport=_transport("a", "b"))
    assert recap["nouveaux"] == 2 and len(recap["ids_nouveaux"]) == 2
    assert await _notifs(db_session, thomas) == []


def test_type_ouvert_a_tous_et_masque_avec_le_menu_dossiers():
    assert notifier.TYPES["veille_nouveautes"] == {
        "libelle": "Nouveaux articles dans les veilles que je suis", "admin": False, "defaut": True}
    assert "veille_nouveautes" in modules_acces.notifications_fermees(frozenset({"dossiers"}))


def test_textes():
    assert veille_notifications.titre("Eau", 1) == "Veille « Eau » : 1 nouvel article"
    assert veille_notifications.contenu(1) == "1 article à lire dans cette veille."
