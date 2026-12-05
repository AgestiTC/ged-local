"""Registre des modèles : `import models` doit déclarer TOUTES les tables et exporter TOUTES les classes.

Pourquoi un processus neuf : la suite de tests a déjà importé tout le monde, ce qui masquerait un
module oublié dans `models/__init__.py`. En production, `create_all` ne crée que les tables des modèles
importés au démarrage : un modèle absent du registre = une table jamais créée (cas de `regroupements`).
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
MODELES = RACINE / "models"
# Hors inventaire : ses tables sont créées en SQL brut (cf. models/inventaire.py), pas par create_all.
FICHIERS = [f for f in sorted(MODELES.glob("*.py")) if f.name not in ("__init__.py", "inventaire.py")]

_TABLE = re.compile(r'^\s*__tablename__\s*=\s*["\'](\w+)["\']', re.M)
_CLASSE = re.compile(r"^class (\w+)\((?:[\w.]*,\s*)*Base(?:,[^)]*)?\):", re.M)

_SONDE = """
import json
import models
from models.document import Base
print(json.dumps({
    "tables": sorted(Base.metadata.tables),
    "all": list(models.__all__),
    "classes": sorted(m.class_.__name__ for m in Base.registry.mappers),
}))
"""


def _processus_neuf() -> dict:
    env = {**os.environ, "DATABASE_URL": os.environ.get("DATABASE_URL", "postgresql+asyncpg://u:p@localhost:5432/d")}
    res = subprocess.run([sys.executable, "-c", _SONDE], cwd=RACINE, env=env,
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr[-2000:]
    return json.loads(res.stdout.strip().splitlines()[-1])


def test_toutes_les_tables_sont_declarees_par_import_models():
    attendues = {t for f in FICHIERS for t in _TABLE.findall(f.read_text(encoding="utf-8"))}
    assert attendues, "aucune table trouvée : le motif de détection est cassé"
    manquantes = attendues - set(_processus_neuf()["tables"])
    assert not manquantes, f"tables non déclarées par `import models` : {sorted(manquantes)}"


def test_all_contient_toutes_les_classes_du_registre():
    sonde = _processus_neuf()
    manquantes = set(sonde["classes"]) - set(sonde["all"])
    assert not manquantes, f"classes absentes de models.__all__ : {sorted(manquantes)}"


def test_all_contient_toutes_les_classes_declarees_dans_models():
    declarees = {c for f in FICHIERS for c in _CLASSE.findall(f.read_text(encoding="utf-8"))}
    assert declarees, "aucune classe trouvée : le motif de détection est cassé"
    manquantes = declarees - set(_processus_neuf()["all"])
    assert not manquantes, f"classes de models/*.py absentes de models.__all__ : {sorted(manquantes)}"
