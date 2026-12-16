"""
Le VRAI worker (worker.py de la branche), avec la relève SeedMover accélérée pour le banc : toutes les 3 s au lieu
de 200 s puis 5 min. Seuls le délai et l'intervalle du module `releve` changent ; la relève, le planificateur, le
verrou PostgreSQL et la cloche sont ceux du code livré.
"""
import asyncio
import runpy
import sys
import types
from datetime import timedelta

sys.path.insert(0, "/app")
from services.telechargements import releve  # noqa: E402

_dormir = asyncio.sleep
releve.asyncio = types.SimpleNamespace(sleep=lambda s: _dormir(min(s, 3)))
releve.INTERVALLE = timedelta(seconds=3)
runpy.run_path("/app/worker.py", run_name="__main__")
