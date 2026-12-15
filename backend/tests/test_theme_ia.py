"""
Thème du lendemain choisi par l'IA locale (plan thèmes des saisons, étape 7) : même calendrier que l'écran,
liste courte de thèmes possibles, repli sur le calendrier, un passage par nuit. Aucun appel réel à l'IA.
"""
import json
import re
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from models.job import Job
from services import job_politique, runtime_config, theme_ia, theme_saison

PARIS = ZoneInfo("Europe/Paris")
CALENDRIER_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "themes" / "calendrier.ts"


def _plages_de_l_ecran() -> dict[str, tuple[tuple, tuple]]:
    texte = CALENDRIER_TS.read_text(encoding="utf-8")
    bloc = texte[texte.index("PLAGES_PAR_DEFAUT"):texte.index("THEME_HORS_FETE")]
    plages = {}
    for ligne in bloc.splitlines():
        m = re.match(r"\s*'?([a-z-]+)'?: \{ debut: (\{[^}]*\}), fin: (\{[^}]*\}) \},", ligne)
        if not m:
            continue

        def borne(b: str) -> tuple:
            if "'paques'" in b:
                return ("paques", int(re.search(r"decalage: (-?\d+)", b).group(1)))
            return ("fixe", int(re.search(r"mois: (\d+)", b).group(1)), int(re.search(r"jour: (\d+)", b).group(1)))
        plages[m.group(1)] = (borne(m.group(2)), borne(m.group(3)))
    return plages


def test_meme_calendrier_que_l_ecran():
    assert _plages_de_l_ecran() == theme_saison.PLAGES_CALENDRIER


def test_paques_reprend_le_calcul_des_conges():
    attendues = {2024: date(2024, 3, 31), 2025: date(2025, 4, 20), 2026: date(2026, 4, 5),
                 2027: date(2027, 3, 28), 2030: date(2030, 4, 21), 2035: date(2035, 3, 25)}
    for annee, jour in attendues.items():
        assert theme_saison.paques(annee) == jour


@pytest.mark.parametrize("jour, attendu", [
    (date(2026, 12, 15), "noel"), (date(2026, 12, 31), "nouvel-an"), (date(2027, 1, 2), "nouvel-an"),
    (date(2027, 1, 6), "epiphanie"), (date(2027, 2, 9), "mardi-gras"), (date(2027, 3, 28), "paques"),
    (date(2026, 10, 31), "halloween"), (date(2026, 6, 1), "neutre"),
    (date(2035, 2, 2), "chandeleur"),     # Mardi gras chevauche : la plage la plus courte gagne
])
def test_theme_du_calendrier(jour, attendu):
    assert theme_saison.theme_du_calendrier(jour) == attendu


def test_candidats_courts_et_jamais_hors_saison():
    assert theme_saison.candidats(date(2026, 12, 15)) == ["noel"]           # rien à demander à l'IA
    assert theme_saison.candidats(date(2026, 12, 31)) == ["nouvel-an", "epiphanie", "noel"]
    assert theme_saison.candidats(date(2026, 10, 20)) == ["neutre", "halloween"]
    for jour in (date(2026, 12, 5), date(2026, 12, 24)):
        assert "halloween" not in theme_saison.candidats(jour)
        assert "neutre" not in theme_saison.candidats(jour)                 # l'IA n'éteint pas Noël


def test_descriptions_pour_chaque_theme():
    assert set(theme_saison.DESCRIPTIONS) == set(theme_saison.THEMES)


@pytest.mark.parametrize("brut, attendu", [
    ('{"theme": "nouvel-an", "raison": "veille du  Jour de l\'an"}', ("nouvel-an", "veille du Jour de l'an")),
    ('{"theme": "HALLOWEEN"}', None),                       # hors liste
    ('{"theme": "inconnu", "raison": "x"}', None),
    ("pas du json", None), ("[]", None), ("", None), (None, None),
])
def test_lire_reponse(brut, attendu):
    assert theme_ia.lire_reponse(brut, ["nouvel-an", "noel"]) == attendu


def test_raison_bornee():
    lu = theme_ia.lire_reponse(json.dumps({"theme": "noel", "raison": "a " * 500}), ["noel"])
    assert lu and len(lu[1]) <= theme_ia.RAISON_MAX


def test_jour_vise():
    assert theme_ia.jour_vise(datetime(2026, 12, 30, 23, 30, tzinfo=PARIS)) == date(2026, 12, 31)
    assert theme_ia.jour_vise(datetime(2026, 12, 31, 1, 0, tzinfo=PARIS)) == date(2026, 12, 31)   # job en retard


@pytest.fixture
def reglages(monkeypatch):
    valeurs: dict[str, str] = {"default_model": "llama3.1:latest"}
    monkeypatch.setattr(runtime_config, "effective",
                        lambda cle: valeurs.get(cle, runtime_config._DEFAULTS[cle]() if cle in runtime_config._DEFAULTS else ""))
    return valeurs


@pytest.mark.asyncio
async def test_choix_de_l_ia_dans_la_liste(reglages):
    vus = []

    async def appel(prompt, modele):
        vus.append((prompt, modele))
        return '{"theme": "nouvel-an", "raison": "Réveillon de la Saint-Sylvestre"}'
    choix = await theme_ia.choisir(date(2026, 12, 31), appel=appel)
    assert choix == {"jour": "2026-12-31", "theme": "nouvel-an", "raison": "Réveillon de la Saint-Sylvestre",
                     "par": "ia", "modele": "llama3.1:latest"}
    prompt = vus[0][0]
    assert "jeudi 31 décembre 2026" in prompt and "- epiphanie :" in prompt and "halloween" not in prompt


@pytest.mark.asyncio
async def test_un_seul_candidat_aucun_appel(reglages):
    async def appel(prompt, modele):
        raise AssertionError("l'IA ne doit pas être appelée")
    choix = await theme_ia.choisir(date(2026, 12, 15), appel=appel)
    assert choix["theme"] == "noel" and choix["par"] == "calendrier"


@pytest.mark.asyncio
@pytest.mark.parametrize("reponse", ['{"theme": "halloween"}', "n'importe quoi", RuntimeError("Ollama absent")])
async def test_repli_sur_le_calendrier(reglages, reponse):
    async def appel(prompt, modele):
        if isinstance(reponse, Exception):
            raise reponse
        return reponse
    choix = await theme_ia.choisir(date(2026, 12, 31), appel=appel)
    assert choix["theme"] == "nouvel-an" and choix["par"] == "calendrier" and choix["raison"].startswith("calendrier")


@pytest.mark.asyncio
async def test_jamais_vers_geco(reglages, monkeypatch):
    monkeypatch.setattr("services.ollama_service.est_geco", lambda m: True)

    async def appel(prompt, modele):
        raise AssertionError("pas d'appel GECO")
    choix = await theme_ia.choisir(date(2026, 12, 31), appel=appel)
    assert choix["par"] == "calendrier"


def test_lot_gpu_et_usage_texte():
    assert "theme_saison" in job_politique.GPU_TYPES
    assert job_politique.priorite("theme_saison") == 1 and job_politique.classe_tache("theme_saison") == "gpu"
    assert runtime_config._USAGE_FAMILLE["theme_saison"] == "texte"


# ─── Planification : une fois par nuit ─────────────────────────────────────────────────────

@pytest.fixture
def cadre(db_session, monkeypatch, reglages):
    import database

    @asynccontextmanager
    async def session():
        yield db_session

    monkeypatch.setattr(database, "AsyncSessionLocal", session)
    monkeypatch.setattr(theme_ia, "maintenant_local", lambda: datetime(2026, 12, 30, 23, 40, tzinfo=PARIS))
    return db_session, reglages


async def _jobs(db) -> list[Job]:
    return list((await db.execute(select(Job).where(Job.type == "theme_saison"))).scalars().all())


@pytest.mark.asyncio
async def test_enfile_une_fois_par_nuit_pour_le_lendemain(cadre):
    db, _ = cadre
    assert await theme_ia.planifier() is not None
    jobs = await _jobs(db)
    assert len(jobs) == 1 and jobs[0].parametres["jour"] == "2026-12-31"
    jobs[0].created_at = datetime(2026, 12, 30, 23, 35, tzinfo=PARIS)
    await db.commit()
    assert await theme_ia.planifier() is None
    assert len(await _jobs(db)) == 1


@pytest.mark.asyncio
async def test_coupe_ou_pas_l_heure(cadre, monkeypatch):
    db, valeurs = cadre
    valeurs["theme_ia_actif"] = "false"
    assert await theme_ia.planifier() is None
    valeurs["theme_ia_actif"] = "true"
    monkeypatch.setattr(theme_ia, "maintenant_local", lambda: datetime(2026, 12, 30, 15, 0, tzinfo=PARIS))
    assert await theme_ia.planifier() is None
    assert await _jobs(db) == []


@pytest.mark.asyncio
async def test_le_handler_range_le_choix(cadre, monkeypatch):
    db, _ = cadre
    ecrit = {}

    async def set_many(_db, data):
        ecrit.update(data)
    monkeypatch.setattr(runtime_config, "set_many", set_many)

    async def choisir(jour, **_):
        return {"jour": jour.isoformat(), "theme": "nouvel-an", "raison": "r", "par": "ia", "modele": "m"}
    monkeypatch.setattr(theme_ia, "choisir", choisir)

    async def report(*_a, **_k):
        return None
    ctx = SimpleNamespace(parametres={"jour": "2026-12-31"}, report=report)
    resultat = await theme_ia._handler(ctx)
    assert resultat["theme"] == "nouvel-an"
    assert json.loads(ecrit[theme_ia.CLE_CHOIX])["jour"] == "2026-12-31"
