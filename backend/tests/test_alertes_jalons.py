"""
Alertes d'échéance des jalons du planning (24/11/2026). Dossiers, jalons et personnes FICTIFS.

Ce qu'on vérifie : la règle (quel palier, quand, pour quels jalons), puis le passage complet en base —
une alerte par palier, jamais deux fois même lue, rien pour un jalon fait, préférence respectée, et
destinée à tout le monde (pas seulement aux administrateurs).
"""
import uuid
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select

from models.auth import Utilisateur
from models.dossier import DossierThematique
from models.jalon import Jalon
from models.notification import POSTE_LOCAL, Notification, NotificationPreference
from services import alertes_jalons as aj
from services import oidc_service, runtime_config

AUJ = date(2026, 12, 1)          # un mardi
ISSUER = "https://sso.test.invalid/webman/sso"


def _j(**kw) -> aj.JalonADater:
    base = dict(id="j1", titre="Échographie fictive", date_prevue=AUJ, precise=True, obligatoire=False,
                fait=False, heure_debut=None, echeance=None, dossier_slug="dossier-fictif",
                dossier_titre="Dossier fictif")
    base.update(kw)
    return aj.JalonADater(**base)


# ─── La règle (pure) ──────────────────────────────────────────────────────────

class TestRegle:
    def test_date_fr(self):
        assert aj.date_fr(date(2026, 12, 1)) == "mardi 1er décembre"
        assert aj.date_fr(date(2026, 12, 3)) == "jeudi 3 décembre"

    @pytest.mark.parametrize("jours,palier,debut", [
        (0, "veille", "Aujourd'hui : "), (1, "veille", "Demain : "),
        (2, "semaine", "Dans 2 jours : "), (7, "semaine", "Dans 7 jours : "),
    ])
    def test_paliers_d_une_date_precise(self, jours, palier, debut):
        ev = aj.alerte(_j(date_prevue=AUJ + timedelta(days=jours)), AUJ)
        assert ev.cle == f"jalon:j1:{palier}" and ev.titre.startswith(debut)
        assert ev.type == aj.TYPE and ev.lien == "/dossiers/dossier-fictif?onglet=planning"

    @pytest.mark.parametrize("jours", [8, 30, -1, -10])
    def test_trop_loin_ou_passe_rien(self, jours):
        assert aj.alerte(_j(date_prevue=AUJ + timedelta(days=jours)), AUJ) is None

    def test_horaire_et_dossier_dans_le_contenu(self):
        ev = aj.alerte(_j(date_prevue=date(2026, 12, 3), heure_debut="14:30"), AUJ)
        assert ev.contenu == "Jeudi 3 décembre à 14 h 30 — Dossier fictif."

    @pytest.mark.parametrize("brut,lu", [("09:00", "9 h"), ("14:30", "14 h 30"), ("8:05", "8 h 05"), ("matin", "matin")])
    def test_heure_fr(self, brut, lu):
        assert aj.heure_fr(brut) == lu

    def test_fait_ou_sans_date_rien(self):
        assert aj.alerte(_j(fait=True), AUJ) is None
        assert aj.alerte(_j(date_prevue=None), AUJ) is None

    def test_periode_seulement_si_obligatoire(self):
        assert aj.alerte(_j(precise=False), AUJ) is None              # un conseil daté au mois : silence
        ev = aj.alerte(_j(precise=False, obligatoire=True, echeance="avant la fin de la 14ᵉ semaine",
                          date_prevue=date(2026, 12, 5)), AUJ)
        assert ev.cle == "jalon:j1:periode"
        assert ev.titre == "À faire à partir du samedi 5 décembre : Échographie fictive"
        assert ev.contenu.startswith("Échéance : avant la fin de la 14ᵉ semaine.")

    def test_type_declare_pour_tous(self):
        from services import notifier
        assert notifier.TYPES[aj.TYPE]["admin"] is False and notifier.TYPES[aj.TYPE]["defaut"] is True


# ─── Le passage complet, en base ──────────────────────────────────────────────

async def _dossier(db) -> DossierThematique:
    d = DossierThematique(titre="Dossier fictif", slug=f"dossier-fictif-{uuid.uuid4().hex[:6]}")
    db.add(d)
    await db.commit()
    return d


async def _jalon(db, d, **kw) -> Jalon:
    j = Jalon(dossier_id=d.id, mois=-3, titre=kw.pop("titre", "Rendez-vous fictif"), **kw)
    db.add(j)
    await db.commit()
    return j


async def _notifs(db) -> list[Notification]:
    return list((await db.execute(select(Notification).order_by(Notification.created_at))).scalars().all())


@pytest.fixture
def sans_terme():
    """Pas de terme saisi : seules les dates réelles comptent."""
    with patch("services.jalons_planning.ancre_courante", return_value=None):
        yield


class TestPassage:
    @pytest.mark.asyncio
    async def test_une_alerte_par_palier_jamais_deux_fois(self, db_session, sans_terme):
        d = await _dossier(db_session)
        j = await _jalon(db_session, d, date_reelle=date(2026, 12, 4), heure_debut="09:00")
        assert await aj.signaler_echeances(db_session, AUJ) == 1
        assert await aj.signaler_echeances(db_session, AUJ) == 0        # passage horaire suivant
        [n] = await _notifs(db_session)
        assert n.cle == f"jalon:{j.id}:semaine" and n.type == aj.TYPE and n.titre.startswith("Dans 3 jours")
        n.lu = True                                                      # lue : ne revient pas non plus
        await db_session.commit()
        assert await aj.signaler_echeances(db_session, AUJ) == 0
        # la veille : nouveau palier, nouvelle alerte
        assert await aj.signaler_echeances(db_session, date(2026, 12, 3)) == 1
        assert (await _notifs(db_session))[-1].cle == f"jalon:{j.id}:veille"

    @pytest.mark.asyncio
    async def test_jalon_fait_ou_lointain_rien(self, db_session, sans_terme):
        d = await _dossier(db_session)
        await _jalon(db_session, d, date_reelle=date(2026, 12, 2), fait=True)
        await _jalon(db_session, d, date_reelle=date(2027, 1, 15))
        await _jalon(db_session, d)                                      # ni date ni terme
        assert await aj.signaler_echeances(db_session, AUJ) == 0
        assert await _notifs(db_session) == []

    @pytest.mark.asyncio
    async def test_preference_coupee_rien(self, db_session, sans_terme):
        db_session.add(NotificationPreference(utilisateur_id=POSTE_LOCAL, alertes={aj.TYPE: False},
                                              seuil_disque_pct=80, seuil_croissance_pct=50, seuil_croissance_gio=5))
        await db_session.commit()
        d = await _dossier(db_session)
        await _jalon(db_session, d, date_reelle=date(2026, 12, 2))
        assert await aj.signaler_echeances(db_session, AUJ) == 0

    @pytest.mark.asyncio
    async def test_auth_active_chacun_la_recoit_pas_seulement_l_admin(self, db_session, sans_terme):
        runtime_config._overrides.update({"auth_active": "true", "oidc_issuer": ISSUER,
                                          "oidc_client_id": "matotheque-test",
                                          "oidc_redirect_uri": "https://ged.test.invalid/api/auth/callback"})
        for role in ("admin", "utilisateur"):
            db_session.add(Utilisateur(emetteur=oidc_service.emetteur_configure(), sub=f"sub-{role}-fictif",
                                       role=role, identifiant=f"{role}-fictif"))
        await db_session.commit()
        d = await _dossier(db_session)
        await _jalon(db_session, d, date_reelle=date(2026, 12, 1))
        assert await aj.signaler_echeances(db_session, AUJ) == 1
        lignes = await _notifs(db_session)
        assert len(lignes) == 2 and all(n.pour_role is None and n.utilisateur_id for n in lignes)
        assert all(n.titre.startswith("Aujourd'hui") for n in lignes)

    @pytest.mark.asyncio
    async def test_terme_saisi_date_calculee_en_sa(self, db_session):
        # Terme fictif au 15/06/2027 (41 SA) : 12 SA = 15/06/2027 - 29 semaines = mardi 24/11/2026.
        d = await _dossier(db_session)
        sa = await _jalon(db_session, d, titre="Échographie T1 fictive", sa=12)
        with patch("services.jalons_planning.ancre_courante", return_value=date(2027, 6, 15)):
            assert await aj.signaler_echeances(db_session, date(2026, 11, 20)) == 1
        [n] = await _notifs(db_session)
        assert n.cle == f"jalon:{sa.id}:semaine" and "mardi 24 novembre" in n.contenu.lower()
