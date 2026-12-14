"""
Tests — résumé quotidien des alertes par mail (`services/alertes_mail.py`). Données fictives, aucun envoi réel.
"""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, update
from test_connexion_mail import (  # noqa: F401 — fixtures partagées
    ADRESSE,
    app_testee,
    evenements,
    mails,
    nav,
    option,
    personne,
)

from models.notification import Notification, NotificationPreference
from services import acces, alertes_mail, notifier, runtime_config
from services.mail import reponse

PARIS = ZoneInfo("Europe/Paris")
HUIT_H = datetime(2026, 12, 14, 8, 20, tzinfo=PARIS)
JOUR = HUIT_H.date()


async def prefs(db, u, **kw) -> NotificationPreference:
    p = NotificationPreference(utilisateur_id=u.id, alertes={}, **({"mail_heure": 8} | kw))
    db.add(p)
    await db.commit()
    return p


async def alerte(db, u, *, type_="jalons_echeance", titre="Rendez-vous secret", lu=False, avant=timedelta(hours=1), **kw):
    db.add(Notification(type=type_, titre=titre, contenu="Détail privé", lu=lu, utilisateur_id=u.id if u else None,
                        created_at=HUIT_H.astimezone(timezone.utc) - avant, **kw))
    await db.commit()


async def relire(db, u) -> NotificationPreference:
    return (await db.execute(select(NotificationPreference).where(NotificationPreference.utilisateur_id == u.id)
                             .execution_options(populate_existing=True))).scalar_one()


def texte(msg) -> str:
    return msg.get_body(("plain",)).get_content()


@pytest.mark.parametrize("heure, dernier, attendu", [
    (None, None, False), (9, None, False), (8, None, True), (6, None, True),
    (8, date(2026, 12, 14), False), (8, date(2026, 12, 13), True)])
def test_est_du(heure, dernier, attendu):
    assert alertes_mail.est_du(heure, dernier, HUIT_H) is attendu


async def test_un_mail_sans_rien_de_personnel_et_un_seul_par_jour(db_session, option, mails):  # noqa: F811
    u = await personne(db_session, mail=ADRESSE)
    await prefs(db_session, u)
    await alerte(db_session, u)
    await alerte(db_session, u, titre="Autre rendez-vous")
    await alerte(db_session, u, type_="idees_evolution", titre="Bilan")
    assert await alertes_mail.envoyer_resumes(db_session, HUIT_H) == 1
    assert await alertes_mail.envoyer_resumes(db_session, HUIT_H + timedelta(hours=1)) == 0
    assert len(mails) == 1 and mails[0]["To"] == ADRESSE
    corps = texte(mails[0])
    assert "Échéances du planning" in corps and ": 2" in corps and "Autres messages" in corps
    for prive in ("secret", "rendez-vous secret", "Autre rendez-vous", "Détail privé", "Bilan"):
        assert prive not in corps
    assert "https://ged.test.invalid" in corps


async def test_rien_de_neuf_pas_de_mail(db_session, option, mails):  # noqa: F811
    u = await personne(db_session, mail=ADRESSE)
    await prefs(db_session, u, mail_dernier=HUIT_H.astimezone(timezone.utc) - timedelta(days=1))
    await alerte(db_session, u, lu=True)
    await alerte(db_session, u, avant=timedelta(days=2))     # déjà signalée par le mail d'avant
    assert await alertes_mail.envoyer_resumes(db_session, HUIT_H) == 0
    assert mails == [] and (await relire(db_session, u)).mail_jour == JOUR


async def test_alerte_du_silence_comptee_a_sa_sortie(db_session, option, mails):  # noqa: F811
    """Écrite avant le dernier mail mais masquée jusque-là : elle compte quand elle apparaît."""
    u = await personne(db_session, mail=ADRESSE)
    hier = HUIT_H.astimezone(timezone.utc) - timedelta(days=1)
    await prefs(db_session, u, mail_dernier=hier)
    await alerte(db_session, u, avant=timedelta(days=2), visible_le=hier + timedelta(hours=2))
    await alerte(db_session, u, type_="taches_echeance", visible_le=hier + timedelta(days=3))   # encore masquée
    assert await alertes_mail.envoyer_resumes(db_session, HUIT_H) == 1
    assert "planning" in texte(mails[0]) and "tâches" not in texte(mails[0])


async def test_jamais_les_alertes_d_un_autre_ni_celles_des_administrateurs(db_session, option, mails):  # noqa: F811
    u = await personne(db_session, mail=ADRESSE)
    autre = await personne(db_session, ident="dominique")
    await prefs(db_session, u)
    await alerte(db_session, autre)
    await alerte(db_session, None, type_="rangement_disque", pour_role="admin")
    assert await alertes_mail.envoyer_resumes(db_session, HUIT_H) == 0 and mails == []


async def test_envoi_manque_dit_et_reporte_au_lendemain(db_session, option, mails, monkeypatch):  # noqa: F811
    u = await personne(db_session, mail=ADRESSE)
    await prefs(db_session, u, mail_dernier=HUIT_H.astimezone(timezone.utc) - timedelta(days=1))
    await alerte(db_session, u)
    bon_envoi = reponse.envoyer_seul

    async def refuse(*a):
        raise reponse.ErreurReponse("mot de passe refusé.")

    monkeypatch.setattr(reponse, "envoyer_seul", refuse)
    assert await alertes_mail.envoyer_resumes(db_session, HUIT_H) == 0
    assert (await relire(db_session, u)).mail_erreur == "mot de passe refusé."
    monkeypatch.setattr(reponse, "envoyer_seul", bon_envoi)
    assert await alertes_mail.envoyer_resumes(db_session, HUIT_H + timedelta(hours=1)) == 0   # pas d'acharnement
    # Le lendemain, l'alerte (toujours non lue) part enfin.
    assert await alertes_mail.envoyer_resumes(db_session, HUIT_H + timedelta(days=1)) == 1
    assert (await relire(db_session, u)).mail_erreur is None


@pytest.mark.parametrize("cas", ["option éteinte", "adresse retirée", "bloquée"])
async def test_conditions_perdues_plus_de_mail(db_session, option, mails, cas):  # noqa: F811
    u = await personne(db_session, mail=None if cas == "adresse retirée" else ADRESSE, bloque=cas == "bloquée")
    await prefs(db_session, u)
    await alerte(db_session, u)
    if cas == "option éteinte":
        runtime_config._overrides["auth_mail_active"] = "false"
    assert await alertes_mail.envoyer_resumes(db_session, HUIT_H) == 0 and mails == []


async def test_reserver_une_seule_fois(db_session, option):  # noqa: F811
    u = await personne(db_session, mail=ADRESSE)
    await prefs(db_session, u)
    assert [await alertes_mail._reserver(db_session, u, JOUR) for _ in range(2)] == [True, False]


@pytest.mark.parametrize("heure, jour", [(7, JOUR), (9, None)])
def test_regler_allume_sans_envoyer_l_ancien(heure, jour):
    p = NotificationPreference(mail_heure=None)
    alertes_mail.regler(p, heure, HUIT_H)
    assert (p.mail_heure, p.mail_jour) == (heure, jour) and p.mail_dernier == HUIT_H
    p.mail_erreur = "x"
    alertes_mail.regler(p, None, HUIT_H)
    assert p.mail_heure is None and p.mail_erreur is None


async def test_preferences_par_la_route(db_session, option, nav, monkeypatch):  # noqa: F811
    monkeypatch.setattr(acces, "TTL_SESSION_S", 30)   # comme en production ; coupé ailleurs dans les tests
    acces.vider_cache_sessions()
    u = await personne(db_session, nav, mail=None)
    url = "/api/notifications/preferences"
    for _ in range(2):   # la 2e passe par la session en cache, qui n'est pas la fiche complète
        assert (await nav.get(url)).json()["mail_adresse"] is None
    assert (await nav.put(url, json={"mail_heure": 8})).status_code == 422      # pas d'adresse confirmée
    await db_session.execute(update(type(u)).where(type(u).id == u.id).values(mail_connexion=ADRESSE))
    await db_session.commit()
    db_session.expire_all()
    r = await nav.put(url, json={"mail_heure": 8})
    assert r.status_code == 200 and (r.json()["mail_heure"], r.json()["mail_adresse"]) == (8, ADRESSE)
    assert (await nav.put(url, json={})).json()["mail_heure"] == 8              # absent : inchangé
    assert (await nav.put(url, json={"mail_heure": 24})).status_code == 422
    assert (await nav.put(url, json={"mail_heure": None})).json()["mail_heure"] is None
    acces.vider_cache_sessions()


def test_libelles_du_catalogue_sans_donnee():
    """Le mail recopie les libellés : ils doivent rester des textes fixes."""
    assert all("{" not in t["libelle"] for t in notifier.TYPES.values())
