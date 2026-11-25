"""
Tika principal absent → le travail de fond attend (25/11/2026)
==============================================================
Nuit du 22/11 : PC-GAME injoignable, tout le travail de fond était retombé sur le Tika du LXC et le
LXC s'est figé deux fois ~40 min (OOM killer). `principal_absent` dit au worker quand retenir les
tâches de fond qui passent par Tika ; sans repli réglé, rien ne change. Adresses FICTIVES.
"""
from unittest.mock import AsyncMock, patch

import pytest

from services import tika_service

PRINCIPAL, REPLI = "http://pc.test:9997", "http://tika:9998"


def _config(**valeurs):
    return patch("services.runtime_config.effective", side_effect=lambda cle: valeurs.get(cle))


@pytest.mark.asyncio
async def test_principal_muet_avec_repli_regle():
    with _config(tika_url=PRINCIPAL, tika_url_repli=REPLI), \
         patch.object(tika_service, "_repond", AsyncMock(return_value=False)) as repond:
        assert await tika_service.principal_absent() is True
    repond.assert_awaited_once_with(PRINCIPAL)


@pytest.mark.asyncio
async def test_principal_qui_repond():
    with _config(tika_url=PRINCIPAL, tika_url_repli=REPLI), \
         patch.object(tika_service, "_repond", AsyncMock(return_value=True)):
        assert await tika_service.principal_absent() is False


@pytest.mark.asyncio
@pytest.mark.parametrize("repli", [None, "", PRINCIPAL, PRINCIPAL + "/"])
async def test_sans_vrai_repli_rien_ne_change(repli):
    """Pas de repli (ou le même Tika) : le worker ne retient rien, sans même interroger Tika."""
    with _config(tika_url=PRINCIPAL, tika_url_repli=repli), \
         patch.object(tika_service, "_repond", AsyncMock(return_value=False)) as repond:
        assert await tika_service.principal_absent() is False
    repond.assert_not_awaited()


@pytest.mark.asyncio
async def test_un_doute_ne_fige_pas_la_file():
    from services import job_worker as jw
    with patch.object(tika_service, "principal_absent", AsyncMock(side_effect=RuntimeError("config"))):
        assert await jw._tika_principal_absent() is False
