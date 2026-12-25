"""
Rappel de la déclaration dans la cloche (25/12/2026). Données FICTIVES, authentification éteinte
(une ligne pour le poste local).

On vérifie : la saison qui déclenche, une seule fois par an même si la notification est supprimée,
de nouveau l'année suivante, et la préférence coupée respectée.
"""
from datetime import date

import pytest
from sqlalchemy import delete, select

from models.config import Config
from models.notification import POSTE_LOCAL, Notification, NotificationPreference
from services.fiscalite import rappel


class TestRegle:
    def test_saison_qui_declenche(self):
        assert rappel.evenement(date(2027, 3, 2)) is not None
        assert rappel.evenement(date(2027, 5, 20)) is not None
        assert rappel.evenement(date(2027, 9, 1)) is None
        assert rappel.evenement(date(2027, 1, 15)) is None

    def test_annee_declaree_et_lien(self):
        ev = rappel.evenement(date(2027, 4, 10))
        assert "2026" in ev.titre and ev.cle == "fiscalite:campagne:2026"
        assert ev.lien == "/admin?onglet=impots" and ev.type == rappel.TYPE


class TestEnBase:
    @pytest.mark.asyncio
    async def test_une_fois_par_an_meme_supprimee(self, db_session):
        assert await rappel.signaler(db_session, date(2027, 3, 5)) is True
        assert len((await db_session.execute(select(Notification))).scalars().all()) == 1
        # La personne supprime la notification : elle ne revient pas à la passe suivante.
        await db_session.execute(delete(Notification))
        await db_session.commit()
        assert await rappel.signaler(db_session, date(2027, 4, 2)) is False
        assert (await db_session.execute(select(Notification))).first() is None
        # L'année suivante, de nouveau.
        assert await rappel.signaler(db_session, date(2028, 3, 1)) is True
        cfg = (await db_session.execute(select(Config).where(Config.cle == rappel.CLE_CONFIG))).scalar_one()
        assert cfg.valeur == "2027"

    @pytest.mark.asyncio
    async def test_hors_saison_rien(self, db_session):
        assert await rappel.signaler(db_session, date(2027, 10, 1)) is False
        assert (await db_session.execute(select(Config).where(Config.cle == rappel.CLE_CONFIG))).first() is None

    @pytest.mark.asyncio
    async def test_preference_coupee_rien_dans_la_cloche(self, db_session):
        db_session.add(NotificationPreference(utilisateur_id=POSTE_LOCAL, alertes={rappel.TYPE: False}))
        await db_session.commit()
        await rappel.signaler(db_session, date(2027, 3, 5))
        assert (await db_session.execute(select(Notification))).first() is None
